"""ETL for UniProt: reaction proteins and the current release (for change detection)."""
from httpx import AsyncClient
from app.config import Settings
from app.etl.sources import fetch
from collections import Counter
from re import search
from app.schemas import PaperCount, ProteinInfo

# Fetches the current release (str) for change detection (skipped if no changes occurred).
async def uniprot_release(http: AsyncClient, settings: Settings) -> str:
    """Obtains the current UniProt release (plain string, in year_version format), read from a response header."""
    url = f"{settings.proteins_url}/uniprotkb/search"
    # The version can only be extracted from a response header, so we fetch the least amount of possible data from a specific protein (constant).
    params = {"query": "accession:P19367", "fields": "accession", "size": 1}
    response = await fetch(http, settings, url, settings.default_request_pause_s, params=params)
    # Extracts the version from the header and removes any possible new line ("\n").
    return response.headers.get("X-UniProt-Release").strip()

# Fetches the data (dict) of a given protein through its id.
async def uniprot_entry(http: AsyncClient, settings: Settings, prot_id: str) -> dict:
    """Obtains the data of a specific protein."""
    url = f"{settings.proteins_url}/uniprotkb/{prot_id}.json"
    # Follow redirection is used to avoid problems if there was any inconsistency between reactome and uniprot.
    response = await fetch(http, settings, url, settings.default_request_pause_s, follow_redirects=True)
    return response.json()

# Functions that work with the extracted data and change it into a suitable format (transform).
# Auxiliary function that fetches the protein's name. It deals with reviewed entries (with recommended name, revised by professionals, and unreviewed ones (automatic, with only the name they were submitted with)).
def full_name_of(protein_entry: dict) -> str:
    """Obtains the official name if the entry is reviewed by experts, otherwise it settles for the first submitted one."""
    # A protein without a description is considered malformed data.
    description = protein_entry["proteinDescription"]
    # Decides which case is handling depending on if the entry has a recommended name or not.
    if "recommendedName" in description:
        return description["recommendedName"]["fullName"]["value"]
    return description["submissionNames"][0]["fullName"]["value"]

# Auxiliary function that fetches the ensembl gene of a protein (generally it's just one), checking the cross reference section to find the ensembl entries and extract the gene id.
def ensembl_gene_of(protein_entry: dict) -> str | None:
    """Obtains the ensembl gene ID of the entry, excluding the version suffix."""
    # Checks the cross reference section to find the first ensembl link (normally they all have the same gene id value).
    for cross_reference in protein_entry.get("uniProtKBCrossReferences", []):
        if cross_reference["database"] != "Ensembl":
            continue # Skips the undesired links.
        # Checks the properties of the ensembl entry to find the gene id value and returns the value once the version (at the end, after .) has been removed.
        for prop in cross_reference["properties"]:
            if prop["key"] == "GeneId":
                return prop["value"].split(".")[0]                         

# Builds the protein information of a molecule through the api output with all the fields defined in the class.
def to_protein(protein_entry: dict) -> ProteinInfo:
    """Obtains the protein information related to a protein molecule."""
    # Builds a dictionary with all the protein comments (all the information related to a protein) to avoid scanning it multiple times, keying by the commentType, representing different kinds of information that will be used further on. 
    comments_by_type = {}
    for comment in protein_entry.get("comments", []): # Default present as comments can be missing in unreviewed entries.
        comments_by_type.setdefault(comment["commentType"], []).append(comment) # We have no guarantee that all types exist (a protein could have a clear function and not be linked to a disease, for instance, or vice versa).
    # Extracts all the function comments and keeps the first text from the first one (normally the only one), if there is one.
    functions = comments_by_type.get("FUNCTION", [])
    functions = functions[0]["texts"][0]["value"] if functions else ""
    # Extracts the listed protein locations for each location comment, which can, in turn, list several places (we also consider the empty case).
    locations = [location["location"]["value"]
        for comment in comments_by_type.get("SUBCELLULAR LOCATION", [])
        for location in comment.get("subcellularLocations", [])]
   
    # Extracts the name of each disease related to the protein, if there are any.
    diseases = [comment["disease"]["diseaseId"]
        for comment in comments_by_type.get("DISEASE", []) if "disease" in comment]
    
    # Obtains the description of the protein variants that could lead to diseases (keeping only the natural variants as they are the only type of entry that can lead to diseases), if any.
    variants = [feature.get("description", "") for feature in 
        protein_entry.get("features", []) if feature["type"] == "Natural variant"]
    # Counts the variants that are proven to be linked to diseases (in for disease correlation, without uncertain significance, causality).
    disease_variant_count = sum(1 for description in variants 
        if description.startswith("in ") and "uncertain significance" not in description) 

    # Obtains a dictionary with the counts of articles per year with the help of a counter, dealing as well with the empty case.
    years = Counter()
    for reference in protein_entry.get("references", []):
        citation = reference.get("citation", {})
        # We only focus on journal articles, so we skip anything else (like submissions).
        if citation.get("citationType") != "journal article":
            continue
        # We only analyse articles, look for dates, which always contain 4 consecutive numbers (which is the only thing we are looking for), so if there is match the matched value can be accessed with group, str before conversion.
        found = search(r"\d{4}", citation.get("publicationDate", ""))
        if found: years[int(found.group())] += 1

    # Builds the protein complement object using the information calculated previously or doing new calculations here.
    return ProteinInfo(
        uniprot_id=protein_entry["primaryAccession"],  # current id.
        full_name=full_name_of(protein_entry),
        gene_id=ensembl_gene_of(protein_entry),
        function=functions, 
        locations=list(dict.fromkeys(locations)),  # we use dict and list conversions to avoid repetition.
        length=protein_entry["sequence"]["length"],  # number of amino acids of each protein.
        diseases=diseases,
        disease_variant_count=disease_variant_count,
        papers_per_year=[PaperCount(year=year, count=count) for year, count in sorted(years.items())], # counter conversion to list of paper counts, like before, sorting by year.
        version=protein_entry["entryAudit"]["entryVersion"], )  # current revision.