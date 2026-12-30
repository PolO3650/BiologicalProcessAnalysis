from typing import Annotated
from fastapi import APIRouter, HTTPException, Query
from app.connections import Graph, find_connection, rebuild_path
from app.deps import CurrentUser
from app.repository import MongoRepository, NotFound
from app.routers.common import Limit, MinCount, Offset, Repo, not_found
from app.schemas import REACTOME_ID_PATTERN, BackupAnalysis, BackupGene, BackupGenePage, Connection, CoverageGroup, EnzymeCoverage, Hub, HubPage, MoleculeKind, HubOrder, PaperEvolution, PaperKind, SourceHealth

router = APIRouter(prefix="/analytics", tags=["analytics"])
# Year format needed for the paper timeline analysis.
Year = Annotated[int | None, Query(ge=1900, le=2030)]

# Auxiliary function used by every analysis: it tells us how old the data of each source is, and the state of the last ru
async def sources_status(repo: MongoRepository, sources: list[str]) -> dict[str, SourceHealth]:
    # Checks the health of the provided sources and builds a dictionary with all the entries.
    return {source: await repo.source_health(source) for source in sources}

# Auxiliary function used by every analysis: looks for the same analysis amongst the saved ones (from any user), and returns its result if the data behind it hasn't changed yet (same versions), adding it to the user's history (None if it has to be calculated).
async def find_saved(repo: MongoRepository, username: str, kind: str, params: dict, sources: dict[str, SourceHealth]) -> dict | None:
    result = await repo.get_analysis(kind, params)
    if result is None: # No one has run this analysis with these parameters yet.
        return None
    for name, health in sources.items():
        if result["sources"][name]["last_changed"] != health.last_changed: # Any of the sources (some use one, other two and one three) has loaded new data.
            return None
    await repo.add_to_history(username, kind, params) # We add the user to the user, date dictionary.
    return {**result, "sources": sources} # Returns the saved result (** turns a dictionary to a series of named parameters), with the current state of their sources, the ones used to calculate it.

# Auxiliary function that splits the enzymes into groups of the same width by coverage and merges all their data into a list of coverage groups.
def coverage_groups(enzymes: list[EnzymeCoverage], number: int) -> list[CoverageGroup]:
    amounts, with_disease, diseases = [0] * number, [0] * number, [0] * number
    for enzyme in enzymes:
        # Multiplying coverage per number divides properly: coverage is the % range of each group, as the product scales the values to a fraction of n and each time the integer changes, it goes to a different group (we divide 1 evenly in n groups with float boundaries, and we classify the enzimes according to the fraction of one of coverage).
        position = min(int(enzyme.coverage * number), number - 1) # values with 1 as a fraction of 1 belongs to the last group (with id numner-1), and min solves the issue.
        amounts[position] += 1 # Accumulate the amount of enzymes that go to each group.
        diseases[position] += enzyme.disease_count # Accumulate the amount of diseases of each group.
        if enzyme.disease_count > 0: with_disease[position] += 1 # Keep track of the enzymes in each group without diseases.
    return [CoverageGroup(
        min_coverage=round(100 * position / number, 1), # Lower boundary, positions are zero indexed.
        max_coverage=round(100 * (position + 1) / number, 1), # Upper boundary, positions are zero indexed.
        enzymes=amounts[position],
        disease_percentage=round(100 * with_disease[position] / amounts[position], 1) if amounts[position] else None, # The if condition accounts for empty groups and avoids zero division.
        average_diseases=round(diseases[position] / amounts[position], 2) if amounts[position] else None) # The if condition accounts for empty groups and avoids zero division.
        for position in range(number)]

# Auxiliary function that builds a query dictionary with the analysis parameters and the state of the sources to see if anyone has run this specific analysis without data changes to reuse the calculations, and returns the result along the source data and query_parameters to reuse it later.
async def fetch_repeated_analysis(analysis_kind: str, sources: list[str], repo: MongoRepository, user: CurrentUser, **params: dict):
    """Obtains the saved result of the analysis (None if it has to be calculated), and also the state of its sources and its query parameters to avoid calculating them again."""
    query_parameters = {name: value for name, value in params.items() if name not in ("limit", "offset")}
    sources = await sources_status(repo, sources)
    # no_cache check added to skip the database trip for the locust test, pop removes the parameter from the dictionary to not affect find_saved nor the future save_analysis method.
    saved = None if query_parameters.pop("no_cache", False) else await find_saved(
        repo, user.username, analysis_kind, query_parameters, sources)
    return saved, sources, query_parameters

# Fetches a list of molecules sorted by different criteria, altered, along the molecules that appear in it (filters) according to the query parameters. Outside of the common ones, we first have sort_by, which changes the way the ranking is done (by the amount of reactions or pathways, reactions by default): it only allows these two modes.
# The others' default values are the most lenient ones (except include_common): kind allows the ranking to be only for proteins, small molecules, or both (default), and we can also include molecules that have at least a certain amount of steps (1 includes everything, the smallest possible value, explaining the annotated type and validation). We can also include the common molecules if we want (but they will hold the highest places in the ranking, so we omit them by default, they're common byproducts or reaction inputs, like water or ATP).
@router.get("/hubs", response_model=HubPage)
async def hubs(repo: Repo, user: CurrentUser, limit: Limit = 20, offset: Offset = 0, sort_by: HubOrder = "steps",
    kind: MoleculeKind | None = None, include_common: bool = False, min_count: MinCount = 1):
    """Ranks all molecules by the number of steps or pathways they take part in applying the query parameter filters to limit the amount/type of molecules in the ranking.
    **Interpretation:** `step_count` tells us how much a molecule is used, and `pathway_count`, how many processes it connects. The higher they are, the more processes would be affected if the molecule was missing."""
    # Fetches the paginated list of molecules filtered using the parameter criteria, and notes down that this user has done this query before.
    molecules, total = await repo.list_hubs(limit, offset, sort_by, kind, include_common, min_count)
    items = [Hub(mol_id=molecule.mol_id, kind=molecule.kind, name=molecule.name,
        step_count=molecule.step_count, pathway_count=molecule.pathway_count) for molecule in molecules]
    await repo.add_to_history(user.username, "hubs", {"sort_by": sort_by, "kind": kind, "include_common": include_common, "min_count": min_count})
    result = HubPage(items=items, total=total, limit=limit, offset=offset, sources=await sources_status(repo, ["reactome"]))
    return result

# Compares how related to diseases the abscense of enzime backup in reactions is (for all the pathways or a single one), by aggregating all enzimes together with a similar backup ratio in the reactions and seeing how many diseases on average occur in every group, the amount of which is variable (query parameter).
@router.get("/backups-diseases", response_model=BackupAnalysis)
async def backups(repo: Repo, user: CurrentUser, pathway_id: Annotated[str | None, Query(pattern=REACTOME_ID_PATTERN)] = None,
    groups: Annotated[int, Query(ge=2, le=10, description="Number of coverage groups to compare")] = 4):
    """Compares the relation with diseases of the enzymes whose steps have a backup and the ones that work alone (dividing them in different groups according to the coverage %, amount of reactions when they have backup divided by the number of reactions they catalyze).
    **Interpretation:** the coverage of an enzyme is the ratio of its steps with a backup with all its steps. About the results: if the percentage of diseases and the diseases average go down as the coverage goes up, it tells us that having backups may protect from diseases, but it's only correlation, not solid proof."""
    # Checks if someone has run the same query beforehand with the same data to avoid calculating it again.
    params, analysis_kind  = locals(), "backups-diseases"
    result, sources, params = await fetch_repeated_analysis(analysis_kind, ["reactome", "uniprot"], **params)
    if result: 
        return BackupAnalysis(**result)
    try:
        enzymes, without_data = await repo.enzyme_coverage(pathway_id) # Obtains the data needed for each enzyme.
    except NotFound as error:
        raise not_found(str(error)) # This happens if the pathway doesn't exist.
    # Stores the result in the database before returning it.
    result = BackupAnalysis(groups=coverage_groups(enzymes, groups), without_data=without_data, sources=sources) # Groups the enzymes.
    await repo.save_analysis(user.username, analysis_kind, params, result)
    return result

# Papers per year about a pathway, a reaction (both from reactome) or a protein (from uniprot): exactly one of them (the years are query parameters that allow to specify a year range, if needed).
@router.get("/papers", response_model=PaperEvolution)
async def papers(repo: Repo, user: CurrentUser, kind: PaperKind, element_id: str, start_year: Year = None, end_year: Year = None):
    """Shows how the research about a pathway, a reaction or a protein (exactly one of the 3 has to be chosen) evolved over the years.
    **Interpretation:** the more papers in the analysis, the more knowledge experts have about the chosen element (there might be papers, especially the most recent ones, that might not have been put in reactome or UniProt yet)."""
    # Parameter validation and object data fetching.
    if start_year and end_year and end_year < start_year:
        raise HTTPException(422, "The ending year in the range has to come after the starting year")
    try:
        if kind == "pathway":
            source, element = "reactome", await repo.get_pathway(element_id)
        elif kind == "reaction":
            source, element = "reactome", await repo.get_reaction(element_id)
        else:
            source, element = "uniprot", await repo.get_molecule(element_id)
    except NotFound:
        raise not_found(f"Element {element_id} with kind {kind}")
    # Obtains the papers per year, dealing with the missing cases, and extracting the papers only of the years within the range as well as getitng the source health data as in every other analysis.
    if source == "reactome":
        all_papers = element.papers_per_year
    else:
        all_papers = element.protein.papers_per_year if element.protein else [] # Just in case the data is missing.
    items = [paper for paper in all_papers if (start_year is None
        or paper.year >= start_year) and (end_year is None or paper.year <= end_year)]
    await repo.add_to_history(user.username, "papers", {"element_id": element_id, "kind": kind, "start_year": start_year, "end_year": end_year})
    return PaperEvolution(name=element.name, items=items, sources=await sources_status(repo, [source]))

# Looks for a paralogue gene that could replace the one of the proteins linked to diseases: their most similar one (it would be the most likely replacement, out of all the possibilities), and replies according to the query parameters provided.
@router.get("/backup-genes", response_model=BackupGenePage)
async def backup_genes(repo: Repo, user: CurrentUser, limit: Limit = 20, offset: Offset = 0,
    min_identity: Annotated[float, Query(ge=50, le=100, description="Minimum similarity to be a possible backup")] = 60):
    """Lists the proteins linked to diseases with the paralogue gene most similar to their own, sorted by the amount of diseases, which could possibly cover for it if it failed.
    **Interpretation:** From `min_identity` on (minimum aminoacid structure % that both proteins should share), they might be similar enough to do the same job, but this isn't proving anything, though."""
    # Checks if someone has run the same query beforehand with the same data, and uses the saved results to obtain the analysis data if there are any.
    params, analysis_kind  = locals(), "backup-genes" 
    result, sources, params = await fetch_repeated_analysis(analysis_kind, ["uniprot", "ensembl"], **params)
    if result: 
        return BackupGenePage(items=result["items"][offset:offset + limit], total=result["total"], 
            limit=limit, offset=offset, without_data=result["without_data"], sources=result["sources"])
    # Fetches all genes to avoid doing a database fetch for each protein. 
    genes = {gene.gene_id: gene for gene in await repo.all_genes()}
    items, without_data = [], 0
    # Iterates through all the proteins, counts the number of uncomplete entries and finds the paralogues of the proteins with diseases, building the backup gene data model in each case with the backup result according to the query parameter.
    for molecule in await repo.all_molecules(kind="protein"):
        protein = molecule.protein
        if protein is not None and not protein.diseases: # The protein is not linked to any disease.
            continue
        if protein is None or protein.gene_id not in genes: # We don't know its diseases or its gene.
            without_data += 1
            continue
        paralogues = genes[protein.gene_id].paralogues
        most_similar = max(paralogues, key=lambda paralogue: paralogue.identity, default=None) # None is used if the gene has no paralogues.
        items.append(BackupGene(protein_id=molecule.mol_id, name=molecule.name, gene_id=protein.gene_id,
            disease_count=len(protein.diseases), most_similar=most_similar,
            possible_backup=most_similar is not None and most_similar.identity >= min_identity)) # It can be used as backup if it has one paralogue with similarity over the boundary.
    items.sort(key=lambda item: (-item.disease_count, item.name))
    result = BackupGenePage(items=items, total=len(items), limit=None, offset=None,
        without_data=without_data, sources=sources)
    await repo.save_analysis(user.username, analysis_kind, params, result)
    return BackupGenePage(items=items[offset:offset + limit], total=len(items), limit=limit, offset=offset,
        without_data=without_data, sources=sources)

# Looks for the shortest path between two entities of any type.
@router.get("/connection", response_model=Connection)
async def connection(repo: Repo, user: CurrentUser, start: str, goal: str, max_depth: Annotated[int, 
    Query(ge=1, le=20, description="Maximum number of steps of the path")] = 10, include_common: bool = False, 
    no_cache: Annotated[bool, Query(description="Makes it so the code doesn't bother checking previous analysis and calculates it again")] = False):
    """Finds how two entities (pathways, reactions, proteins, small molecules or genes) are connected by the shortest path excluding the common molecules by default to get significative results.
    **Interpretation:** the shorter the path found, the more directly related the elements are (each jump is explained and it depends on the types on both ends), common molecules (water, ATP...) are skipped by default because them taking part in so many reactions wouldn't give meaningful results. With cutoff true, we are saying that we didn't find results because the maximum path length was reached, so there's hope for results if it gets increased."""
    # Checks if someone has run the same query beforehand with the same data to avoid calculating it again.
    params, analysis_kind  = locals(), "connection"
    result, sources, params = await fetch_repeated_analysis(analysis_kind, ["reactome", "uniprot", "ensembl"], **params)
    if result: 
        return Connection(**result)
    # Initializes the graph with the whole database model's data and makes sure that both ends exist in the database before running the BFS algorithm, obtaining the whole sequence from its output.
    graph = Graph(await repo.all_pathways(), await repo.all_reactions(),
        await repo.all_molecules(), await repo.all_genes())
    for entity_id in (start, goal):
        if entity_id not in graph:
            raise not_found(f"Entity '{entity_id}'")
    node, cutoff = find_connection(graph, start, goal, max_depth, include_common)
    result = Connection(found=node is not None, cutoff=cutoff, steps=rebuild_path(graph, node), sources=sources)
    await repo.save_analysis(user.username, analysis_kind, params, result)
    return result