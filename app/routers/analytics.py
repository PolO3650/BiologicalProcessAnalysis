from typing import Annotated
from fastapi import APIRouter, HTTPException, Query
from app.connections import Graph, find_connection, rebuild_path
from app.repository import MongoRepository, NotFound
from app.routers.common import Limit, MinCount, Offset, Repo, not_found
from app.routers.reactions import PathwayFilter
from app.schemas import MOLECULE_ID_PATTERN, REACTOME_ID_PATTERN, BackupAnalysis, BackupGene, BackupGenePage, Connection, CoverageGroup, EnzymeCoverage, Hub, HubPage, MoleculeKind, HubOrder, PaperEvolution, SourceHealth

router = APIRouter(prefix="/analytics", tags=["analytics"])
# Year format needed for the paper timeline analysis.
Year = Annotated[int | None, Query(ge=1900, le=2030)]

# Auxiliary function used by every analysis: it tells us how old the data of each source is, and the state of the last ru
async def sources_status(repo: MongoRepository, sources: list[str]) -> dict[str, SourceHealth]:
    # Checks the health of the provided sources and builds a dictionary with all the entries.
    return {source: await repo.source_health(source) for source in sources}

# Splits the enzymes into groups of the same width by coverage and merges all their data into a list of coverage groups.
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
        disease_percentage=round(100 * with_disease[position] / amounts[position], 1) if amounts[position] else None, # The if condition accounts for empty groups and avoids zero divison.
        average_diseases=round(diseases[position] / amounts[position], 2) if amounts[position] else None) # The if condition accounts for empty groups and avoids zero divison.
        for position in range(number)]

# Fetches a list of molecules sorted by different criteria, altered, along the molecules that appear in it (filters) according to the query parameters. Outside of the common ones, we first have sort_by, which changes the way the ranking is done (by the amount of reactions or pathways, reactions by default): it only allows these two modes.
# The others' default values are the most lenient ones (except include_common): kind allows the ranking to be only for proteins, small molecules, or both (default), and we can also include molecules that have at least a certain amount of steps (1 includes everything, the smallest possible value, explaining the annotated type and validation). We can also include the common molecules if we want (but they will hold the highest places in the ranking, so we omit them by default, they're common byproducts or reaction inputs, like water or ATP).
@router.get("/hubs", response_model=HubPage)
async def hubs(repo: Repo, limit: Limit = 20, offset: Offset = 0, sort_by: HubOrder = "steps",
    kind: MoleculeKind | None = None, include_common: bool = False, min_count: MinCount = 1):
    """Ranks all molecules by the number of steps or pathways they take part in applying the query parameter filters to limit the amount/type of molecules in the ranking."""
    # Fetches the list of molecules filtered using the parameter criteria, converts everything in the list to the Hub model and builds the paginated item with the correct amount of data.
    molecules, total = await repo.list_hubs(limit, offset, sort_by, kind, include_common, min_count)
    items = [Hub(mol_id=molecule.mol_id, kind=molecule.kind, name=molecule.name,
        step_count=molecule.step_count, pathway_count=molecule.pathway_count) for molecule in molecules]
    return HubPage(items=items, total=total, limit=limit, offset=offset,
        sources=await sources_status(repo, ["reactome"]))

# Compares how related to diseases the absense of enzime backup in reactions is (for all the pathways or a single one), by aggregating all enzimes together with a similar backup ratio in the reactions and seeing how many diseases on average occur in every group, the amount of which is variable (query parameter).
@router.get("/backups-diseases", response_model=BackupAnalysis)
async def backups(repo: Repo, pathway_id: Annotated[str | None, Query(pattern=REACTOME_ID_PATTERN)] = None,
    groups: Annotated[int, Query(ge=2, le=10, description="Number of coverage groups to compare")] = 4):
    """Compares the relation with diseases of the enzymes whose steps have a backup and the ones that work alone (dividing them in different groups according to the coverage %, amount of reactions when they have backup divided by the number of reactions they catalyze)."""
    try:
        enzymes, without_data = await repo.enzyme_coverage(pathway_id) # Obtains the data needed for each enzyme 
    except NotFound as error:
        raise not_found(str(error)) # This happens if the pathway doesn't exist.
    return BackupAnalysis(groups=coverage_groups(enzymes, groups), without_data=without_data,
        sources=await sources_status(repo, ["reactome", "uniprot"])) # Groups the enzymes and obtains the sources' status data.

# Papers per year about a pathway, a reaction (both from reactome) or a protein (from uniprot): exactly one of them (the years are query parameters that allow to specifiy a year range, if needed).
@router.get("/papers", response_model=PaperEvolution)
async def papers(repo: Repo, pathway_id: PathwayFilter = None, reaction_id: Annotated[str | None, Query(pattern=REACTOME_ID_PATTERN)] = None,
    protein_id: Annotated[str | None, Query(pattern=MOLECULE_ID_PATTERN)] = None, start_year: Year = None, end_year: Year = None):
    """Shows how the research about a pathway, a reaction or a protein (exactly one of the 3 has to be chosen) evolved over the years."""
    # Parameter validation: only one element allowed (exactly one), and object data fetching.
    if sum(element is not None for element in (pathway_id, reaction_id, protein_id)) != 1:
        raise HTTPException(422, "Choose exactly one: a pathway, a reaction or a protein")
    if start_year and end_year and end_year < start_year:
        raise HTTPException(422, "The ending year in the range has to come after the starting year")
    try:
        if pathway_id:
            id_value, source = pathway_id, "reactome"
            element = await repo.get_pathway(pathway_id)
        elif reaction_id:
            id_value, source = reaction_id, "reactome"
            element = await repo.get_reaction(reaction_id)
        else:
            id_value, source = protein_id, "uniprot"
            element  = await repo.get_molecule(protein_id)
    except NotFound:
        raise not_found(f"Element {id_value}")
    # Obtains the papers per year, dealing with the missing cases, and extracting the papers only of the years within the range as well as getitng the source health data as in every other analysis.
    if source == "reactome":
        all_papers = element.papers_per_year
    else:
        all_papers = element.protein.papers_per_year if element.protein else [] # Just in case the data is missing.
    items = [paper for paper in all_papers if (start_year is None 
        or paper.year >= start_year) and (end_year is None or paper.year <= end_year)]
    return PaperEvolution(name=element.name, items=items, sources=await sources_status(repo, [source]))

# Looks for a paralogue gene that could replace the one of the proteins linked to diseases: their most similar one (it would be the most likely replacement, out of all the possibilities), and replies according to the query parameters provided.
@router.get("/backup-genes", response_model=BackupGenePage)
async def backup_genes(repo: Repo, limit: Limit = 20, offset: Offset = 0,
    min_identity: Annotated[float, Query(ge=50, le=100, description="Minimum similarity to be a possible backup")] = 60):
    """Lists the proteins linked to diseases with the paralogue gene most similar to their own, sorted by the amount of diseases, which could possibly cover for it if it failed."""
    genes = {gene.gene_id: gene for gene in await repo.all_genes()} # Fetches all genes to avoid doing a database fetch for each protein. 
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
    return BackupGenePage(items=items[offset:offset + limit], total=len(items), limit=limit, offset=offset,
        without_data=without_data, sources=await sources_status(repo, ["uniprot", "ensembl"]))

# Looks for the shortest path between two entities of any type.
@router.get("/connection", response_model=Connection)
async def connection(repo: Repo, start: str, goal: str, max_depth: Annotated[int, 
    Query(ge=1, le=20, description="Maximum number of steps of the path")] = 10, include_common: bool = False):
    """Finds how two entities (pathways, reactions, proteins, small molecules or genes) are connected by the shortest path excluding the common molecules by default to get significative results."""
    # Initializes the graph with the whole database model's data and makes sure that both ends exist in the database before running the BFS algorithm, obtaining the whole sequence from its output.
    graph = Graph(await repo.all_pathways(), await repo.all_reactions(),
        await repo.all_molecules(), await repo.all_genes())
    for entity_id in (start, goal):
        if entity_id not in graph:
            raise not_found(f"Entity '{entity_id}'")
    node, cutoff = find_connection(graph, start, goal, max_depth, include_common)
    return Connection(found=node is not None, cutoff=cutoff, steps=rebuild_path(graph, node),
        sources=await sources_status(repo, ["reactome", "uniprot", "ensembl"]))