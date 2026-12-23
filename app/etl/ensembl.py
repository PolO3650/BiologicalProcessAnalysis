"""ETL for Ensembl: genes, their paralogues, and the current release (for change detection)."""
from httpx import AsyncClient
from app.config import Settings
from app.etl.sources import fetch
from typing import get_args
from app.schemas import ChromosomeKind, Gene, Paralogue

# Ensembl's endpoints only provide JSON responses if asked (except with the version, where it is supposed to be default but used just in case).
JSON_HEADER = {"Accept": "application/json"}

# The set of accepted chromosomes defined by the chromosome type from schema.py, built with the help of the get args function.
CHROMOSOMES = set(get_args(ChromosomeKind))

# Fetches the current release (int, and it gets casted to str) for change detection (skipped if no changes occurred).
async def ensembl_release(http: AsyncClient, settings: Settings) -> str:
    """Obtains the current Ensembl release (number inside a json message that gets extracted and casted)."""
    url = f"{settings.genes_url}/info/data"
    response = await fetch(http, settings, url, settings.ensembl_request_pause_s, headers=JSON_HEADER)
    return str(response.json()["releases"][0])

# Fetches the data (dict) of a given set of genes through their ids using a post request.
async def ensembl_genes(http: AsyncClient, settings: Settings, gene_ids: list[str]) -> dict:
    """Obtains the data of a group of genes through their ids in one post request: there is real data only for the ids ensembl recognizes, None for the others ."""
    url = f"{settings.genes_url}/lookup/id"
    response = await fetch(http, settings, url, settings.ensembl_request_pause_s, 
        method="POST",json={"ids": gene_ids}, headers=JSON_HEADER)
    return response.json()

# Fetches the paralogue (genes that evolved from the same baseline) data (list of genes) of a given gene through its id.
async def ensembl_paralogues(http: AsyncClient, settings: Settings, gene_id: str) -> list[dict]:
    """Obtains the paralogues of a human gene, one dictionary per paralogue gene."""
    url = f"{settings.genes_url}/homology/id/human/{gene_id}"
    # We only want the paralogue data (the url also gives data related to other species) and we aren't interested in the sequence.
    params = {"type": "paralogues", "sequence": "none"} 
    response = await fetch(http, settings, url, 
        settings.ensembl_request_pause_s, params=params, headers=JSON_HEADER)
    # We extract the data we need from the message, a format found by testing, which is the gene id and percentage of resemblance with the original gene, dealing as well with genes without paralogues.
    data = response.json()["data"]
    return data[0]["homologies"] if data else []

# Functions that work with the extracted data and change it into a suitable format (transform).
# Builds a list of paralogues through the gene homologies' api output with all the fields defined in the class.
def to_paralogues(gen_homologies: list[dict], all_genes_data: dict, stored_gen_ids: set[str]) -> list[Paralogue]:
    """Obtains the paralogues of a gene (similarity percentage and id from the homology, symbol from the gene data, if it's there)."""
    paralogues = []
    # Goes through all the homologies entries to extract all the paralogue data (id and similarity percentage, which, for a well formed message, should be there), and the symbol (name) from the rest of the gene data (allowing null if it's missing).
    for homology in gen_homologies:
        target_id = homology["target"]["id"]
        info = all_genes_data.get(target_id) or {} # If it doesn't have an entry, symbol will be None.
        paralogues.append(Paralogue(gene_id=target_id, symbol=info.get("display_name"),
            identity=homology["source"]["perc_id"], stored=target_id in stored_gen_ids)) # The paralogue genes are also stored if they show as genes in another protein entry.
    return paralogues

# Builds a gene through the gene api output with all the fields defined in the class.
def to_gene(gene_data: dict, proteins: list[str], paralogues: list[Paralogue]) -> Gene:
    """Obtains a gene from the api's gene data, the proteins it encodes and its paralogues."""
    chromosome = gene_data["seq_region_name"]
    return Gene(
        gene_id=gene_data["id"],
        version=gene_data["version"],
        symbol=gene_data.get("display_name", gene_data["id"]), # If it's missing it will be None, so we put the id instead.
        chromosome=chromosome if chromosome in CHROMOSOMES else None, # We only accept chromosomes from the constant list upwards.
        length=gene_data["end"] - gene_data["start"] + 1, # Length of the gene in nucleotides (+1 as it takes both ends into account).
        proteins=proteins, # Received as a parameter, calculated somewhere else.
        paralogues=paralogues,
        start=gene_data["start"]) # Gene's position in the chromosome, used to draw where the gene is.