"""ETL for the BiologicalProcessAnalysis API: extract, transform, load, starter of the flow, relies on the methods of the other classes to work. Every remote call has a timeout. Transient failures are retried with exponential backoff (unless retry after is provided), errors that a retry cannot fix are raised at once."""
from asyncio import sleep
from logging import getLogger
from httpx import HTTPStatusError, AsyncClient
from app.config import Settings, get_catalog
from app.etl.ensembl import ensembl_genes, ensembl_paralogues, ensembl_release, to_gene, to_paralogues
from app.etl.reactome import reaction_molecules, reactome_entry, reactome_reaction_ids, reactome_reaction_participants, reactome_release, to_molecules, to_pathway, to_reaction
from app.etl.uniprot import to_protein, uniprot_entry, uniprot_release
from app.repository import MongoRepository
from app.etl.sources import SourceUnavailable

# Adapted to the project's characteristics: sources also has the function that loads the data for each API and their dependencies.
logger = getLogger("bioprocesses.etl")
# Batch fetching for the post ensembl requests.
GENE_BATCH = 200
 
# Auxiliary function that handles every load function's failures (they all share the same structure) (either http status code failures, attempts exhausted failures and others, writing everything in the errors list).
def note_failure(failed_element: str, error: Exception, counts: dict, errors: list[str]) -> None:
    """Handles every load function's failures (http codes, unavailable source and unexpected failures) and writes everything inside the error list."""
    if isinstance(error, HTTPStatusError):  
        # If the resource isn't found, that is not considered an error (mismatch between apis), but we still keep track of it and log it appropriately.
        if error.response.status_code == 404:
            counts["missing"] += 1
            logger.warning("%s does not exist in the source", failed_element)
        else:
            errors.append(f"{failed_element}: rejected (HTTP {error.response.status_code})")
    elif isinstance(error, SourceUnavailable): # Every attempt failed.
        errors.append(f"{failed_element}: unavailable ({error})")
    else: # Something else happened in the code (format error, missing fields, ...).
        logger.warning("%s could not be processed", failed_element, exc_info=error)
        errors.append(f"{failed_element}: unexpected format ({type(error).__name__})")

# Auxiliary function that does batch fetching for genes (to not overwhelm the api if there are a lot of genes to fetch, we split the request workload), getting the data in dictionary form, with value None if the genes weren't found.
async def fetch_genes(http: AsyncClient, settings: Settings, gene_ids: list[str]) -> dict:
    """Obtains the data of the required genes through batch requests (possibly not all at once) in dictionary form, keyed by id, with value None if ensembl couldn't locate the gene."""
    genes_data = {}
    for start in range(0, len(gene_ids), GENE_BATCH): # At most 200 genes per request.
        gene_group = gene_ids[start:start + GENE_BATCH]
        genes_data.update(await ensembl_genes(http, settings, gene_group)) # Accumulates data by merging dictionaries together.
    return genes_data

# Fetches the pathways related data from reactome for every pathway in the catalog, but also the data related to their reactions and molecules, handling failures accordingly and storing the new changes as well as the total amount of items, correctly fetched, inserted and updated elements.
async def load_reactome(repo: MongoRepository, http: AsyncClient, settings: Settings,
        counts: dict, errors: list[str]) -> None:
    """Obtains the pathways data from the catalog, their reactions and the related molecules, dealing with failures and sub-pathways, updating the data and calculating the run counters accordingly."""
    catalog = get_catalog()
    pathway_entries, pathway_steps, reaction_pathways = {}, {}, {}
    # Fetches the pathway information from the accepted pathways as well as the step ids, handling errors when they happen.
    for pathway_id in catalog.pathway_ids():
        counts["items"] += 1
        try:
            pathway_data = await reactome_entry(http, settings, pathway_id)
            step_ids = await reactome_reaction_ids(http, settings, pathway_id)
        except Exception as error:
            note_failure(pathway_id, error, counts, errors)
            continue
        # Stores the data in the correct dictionaries, and for every step it also stores in a list the pathways it belongs to (a reaction can belong to more than one pathways) (we don't deal with subpathways yet).
        counts["fetched"] += 1
        pathway_entries[pathway_id], pathway_steps[pathway_id] = pathway_data, step_ids
        for step_id in step_ids:
            reaction_pathways.setdefault(step_id, []).append(pathway_id)
    # Fetches the reaction data for all the reactions involved in our pathways (only once if it's in more than one), and builds (and stores for later, by id) the reactions after fetching their participants, dealing with failures as well.
    reactions, all_participants, pathways = {}, [], []
    for step_id, pathway_ids in reaction_pathways.items():
        try:
            pathway_data = await reactome_entry(http, settings, step_id)
            if pathway_data["schemaClass"] == "Pathway": # We discard sub-pathways, as their reactions have been obtained previously in another step.
                continue
            counts["items"] += 1 # Counts everything (reactions here, pathways upwards).
            participants = await reactome_reaction_participants(http, settings, step_id)
            reactions[step_id] = to_reaction(pathway_data, participants, pathway_ids)
        except Exception as error: # Failure dealing code.
            note_failure(step_id, error, counts, errors)
            continue
        counts["fetched"] += 1 # Only counts success (reactions here, pathways upwards).
        # Accumulates all participant data (dictionary) in a list for later (molecule construction).
        all_participants.extend(participants)

    # Builds the following attribute of reactions through preceding: we only consider the reactions we have calculated for it (we can't edit a reaction we don't have).
    for reaction in reactions.values():
        for previous_id in reaction.preceding: # A reaction could have more than one preceding step.
            if previous_id in reactions:
                reactions[previous_id].following.append(reaction.st_id) # The preceding reaction of the current reaction has the current reaction as next.
    # Iterates through each pathway steps and only keeps the reaction data models (not subpathways), handling errors when needed.
    for pathway_id, pathway_data in pathway_entries.items():
        own_reactions = [reactions[step_id] for step_id in pathway_steps[pathway_id] if step_id in reactions]
        try:
            pathways.append(to_pathway(pathway_data, own_reactions, catalog.category_of(pathway_id)))
        except Exception as error: # Failure dealing code.
            note_failure(pathway_id, error, counts, errors)
    # Builds the molecules using the participants (all the molecules seen), the reactions (for the counters), and the common molecules (set to avoid possible repetitions).
    found_reactions = list(reactions.values()) # Dict value casting to a list.
    molecules = to_molecules(all_participants, found_reactions, set(catalog.common_molecules))
    # Obtains the participant dictionary (molecules per reaction, built from inputs, outputs and enzymes) for the reactions, stores everything (the pathways go last because they're key for the skip check) and adds up all the counters.
    molecules_per_reaction = {reaction.st_id: reaction_molecules(reaction) for reaction in found_reactions}
    reactions_stored = await repo.save_reactions(found_reactions, molecules_per_reaction)
    molecules_stored = await repo.save_molecules(molecules)
    pathways_stored = await repo.save_pathways(pathways)
    counts["inserted"] = reactions_stored["inserted"] + molecules_stored["inserted"] + pathways_stored["inserted"]
    counts["updated"] = reactions_stored["updated"] + molecules_stored["updated"] + pathways_stored["updated"]

# Fetches the protein related data from uniprot for every protein in the database, handling failures accordingly and storing the new changes as well as the total amount of items, correctly fetched, inserted and updated proteins.
async def load_uniprot(repo: MongoRepository, http: AsyncClient, 
    settings: Settings, counts: dict, errors: list[str]) -> None:
    """Obtains the uniprot protein data of the database proteins, deals with failures, updates the data and calculates the run counters accordingly."""
    for molecule in await repo.all_molecules(kind="protein"):
        counts["items"] += 1
        try:
            # Fetches the protein data and converts to the data model defined in schemas.py. 
            protein = to_protein(await uniprot_entry(http, settings, molecule.mol_id))   # extract + transform
        except Exception as error: # Failure dealing code.
            note_failure(molecule.mol_id, error, counts, errors)
            continue      
        stored = await repo.save_protein(molecule.mol_id, protein)
        counts["fetched"] += 1
        counts["inserted"] += stored["inserted"]
        counts["updated"] += stored["updated"]

# Fetches the gene data and paralogues from ensembl for every gene in the database, handling failures accordingly and storing the new changes as well as the total amount of items, correctly fetched, inserted and updated genes. 
async def load_ensembl(repo: MongoRepository, http: AsyncClient, 
    settings: Settings, counts: dict, errors: list[str]) -> None:
    """Obtains the ensembl gene data and paralogues of the database genes, deals with failures, updates everything and calculates the run counters accordingly."""
    # Obtains all the data related to the base genes, first accumulating all the genes as keys with the proteins they codify (can be more than one) as the value, and then batch fetching the data of all of the gen keys in the dictionary.
    gene_proteins = {}
    for molecule in await repo.all_molecules(kind="protein"):
        if molecule.protein and molecule.protein.gene_id: # Skips proteins without UniProt data (due to partial runs/errors/data missing) or without a gene (for similar reasons as before).
            gene_proteins.setdefault(molecule.protein.gene_id, []).append(molecule.mol_id)
    genes_data = await fetch_genes(http, settings, list(gene_proteins))
    # Obtains the paralogues of each gene, detecting the cases where ensembl didn't find information about the gene, counting all the requested genes for later.
    homologies = {}
    for gene_id in genes_data:
        counts["items"] += 1
        if genes_data.get(gene_id) is None: # Ensembl doesn't know this gene.
            counts["missing"] += 1
            continue
        # Fetches and stores the paralogue data of each gene with data (extract), dealing with failures and increasing the fetched count as at this point the main data about a gene is present, with a try, unlike with the batch fetching: without the gene data we have nothing.
        try:
            homologies[gene_id] = await ensembl_paralogues(http, settings, gene_id)
        except Exception as error: # Failure dealing code.
            note_failure(gene_id, error, counts, errors)
            continue
        counts["fetched"] += 1
    
    # Fetches the data of the homologies that aren't related to any protein (we need their names), inside a try catch to not consider the whole run failed if this fails (only partial) as this isn't critical.
    paralogue_ids = {homology["target"]["id"] for found in homologies.values() for homology in found}
    try:
        # We only ask for the paralogue data we don't have already thanks to set difference (ids in paralogues we still haven't asked for yet).
        genes_data.update(await fetch_genes(http, settings, sorted(paralogue_ids - set(genes_data))))
    except Exception as error: # Failure dealing code.
        note_failure("paralogue names", error, counts, errors)
    # Iterates all the genes (everything is homologies even if it doesn't have paralogue data), transforms the data into database models (with error handling), saves everything and updates the required counters.
    genes = []
    stored_gene_ids = set(homologies) # We only need the ids for the paralogue function, we calculate it only once.
    for gene_id, found in homologies.items():
        try:
            paralogues = to_paralogues(found, genes_data, stored_gene_ids)
            genes.append(to_gene(genes_data[gene_id], gene_proteins[gene_id], paralogues))
        except Exception as error:
            note_failure(gene_id, error, counts, errors)
    stored = await repo.save_genes(genes)
    counts["inserted"] += stored["inserted"]
    counts["updated"] += stored["updated"]

 # Adapted to the project's characteristics: sources also has the function that loads the data for each API and their dependencies.
SOURCES = {
    "reactome": (reactome_release, load_reactome, None),
    "uniprot": (uniprot_release, load_uniprot, "reactome"),
    "ensembl": (ensembl_release, load_ensembl, "uniprot"),}

# Auxiliary function that checks if a new run of the parameter source is needed (if the release didn't change, the previous one was successful and there are no changes in the pathways or in the sources' dependency data, we can skip the run).
async def is_up_to_date(source: str, release: str, repo: MongoRepository) -> bool:
    """Evaluates if a new run of the provided source is needed, based on the previous ones that saved data, the previous run's api releases and the source dependencies."""
    last = await repo.last_load(source)
    # If the data has never been loaded, errors happened or data was extracted from another release, then we need a new run.
    if last is None or last.status != "succeeded" or last.release != release:
        return False
    # For reactome only (the only one without a dependency), if there are changes in the pathways from the catalog we might need a new run.
    previous_source = SOURCES[source][2]
    if previous_source is None:
        # If any pathway inside the json (we use set to delete possible duplicates) is not stored then we will need a new run (that's why the set comparison is here for).
        stored = {pathway.st_id for pathway in await repo.all_pathways()}
        return set(get_catalog().pathway_ids()) <= stored
    # UniProt and Ensembl: we need to check if the last run that saved data (following their dependencies, reactome for uniprot, and uniprot for ensembl), ended before the previous of their own kind started (otherwise, there might be new data).
    previous = await repo.last_load(previous_source)
    return previous is None or previous.finished_at <= last.started_at

# Runs the etl code (extract data, transform it and load it in the database), without forgetting to log everything and handle any possible errors that may arise from other calls done as a consequence of this method.
async def run_etl(source: str, run_id: str, repo: MongoRepository, 
    http: AsyncClient, settings: Settings, force: bool) -> None:
    """Executes the etl code, skipping when appropriate, handling the run status and possible errors finishing the run at the end and logging everything."""
    logger.info("ETL run %s started (%s)", run_id, source)
    get_release, load, _ = SOURCES[source] # We obtain the functions needed for the specific source we're using (we don't need the dependency here).
    counts = {"items": 0, "fetched": 0, "inserted": 0, "updated": 0, "missing": 0}
    errors: list[str] = []
    release = None
    try:
        # If nothing has changed since the last time we checked, we can skip the run, unless we want to force it (force True).
        release = await get_release(http, settings)
        if not force and await is_up_to_date(source, release, repo):
            status = "skipped"
        else:
            # Calls the appropriate load based on the source type thanks to the source dictionary.
            await load(repo, http, settings, counts, errors) 
            if not errors:
                status = "succeeded"
            elif counts["fetched"] > 0: # If something was fetched not everything failed, so it's partial (there are some errors too).
                status = "partial"
            else:
                status = "failed"
    except SourceUnavailable as error: # The source is down and the release request failed.
        errors.append(f"{source}: unavailable ({error})")
        status = "failed"
    except Exception as error:
        logger.exception("ETL run %s crashed (%s)", run_id, source)
        errors.append(f"unexpected error: {type(error).__name__}")
        status = "failed"
    await repo.finish_run(run_id, status, release, errors, **counts)
    logger.info("ETL run %s finished: %s, %s, %d errors (%s)", run_id, status, counts, len(errors), source)

# Runs the ETLs of all the sources periodically (the ones without changes and consistent previous results are skipped), and it only ends when the app closes.
async def schedule_runs(repo: MongoRepository, http: AsyncClient, settings: Settings) -> None:
    """Runs every source in order, and waits for the interval defined in the settings before doing it again."""
    while True:
        for source in SOURCES: # In order (dependencies matter, each one uses the data of the previous one).
            try:
                run = await repo.create_run(source, force=False)
                await run_etl(source, run.run_id, repo, http, settings, force=False)
            except Exception: # Error handling code: we log what happened and try again in the next round, skipping the source for now.
                logger.exception("scheduled run could not be completed (%s)", source)
        await sleep(settings.etl_interval_minutes * 60) # We wait a day before running it again by default.