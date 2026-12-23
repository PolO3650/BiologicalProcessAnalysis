"""Configuration from environment variables (or a local .env file)."""
from functools import lru_cache
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.schemas import MoleculeId, ReactomeId
from json import load

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "bioprocesses" # fitting name for the project's database.
    processes_url: str = "https://reactome.org/ContentService" # API url for the processes and reactions.
    proteins_url: str = "https://rest.uniprot.org" # API url for the proteins.
    genes_url: str = "https://rest.ensembl.org" # API url for the genes.
    source_timeout_s: float = 20.0 # common value for all sources, quadrupled because of ensembl and the post message.
    source_max_attempts: int = 4 # common value for all sources.
    source_backoff_s: float = 0.5 # common value for all sources.
    ensembl_request_pause_s: float = 0.1 # required by ensembl to not surpass the rate of 15 calls per second.
    reactome_request_pause_s: float = 0.3 # required by reactiome to use to avoid overwhelming it with requests despite no clearly defined limit, a message with 429 (too many requests) was observed with lower pause rates, so the pause between requests was increased).
    uniprot_request_pause_s: float = 0.7 # required by uniprot to use to avoid overwhelming it with requests (despite no clearly defined limit, a message with 429 (too many requests) was observed with lower pause rates, so the pause between requests was increased).
    catalog_file: str = "catalog.json" # file with the common molecules and the category classification.
    etl_interval_minutes: int = 24 * 60 # minutes of a day, as the etl runs need to be done daily.
    jwt_secret: str # no default: the app must not start without it.
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    admin_username: str | None = None
    admin_password: str | None = None
    cors_origins: list[str] = [] # e.g. ["http://localhost:5173"].
    log_level: str = "INFO"

# Auxiliary class used to store the data from the json catalog, with the pathways' category classification info and the common molecules.
class Catalog(BaseModel):
    """The chosen pathways classified by category and the common molecules skipped in several analysis."""
    categories: dict[str, list[ReactomeId]]
    common_molecules: list[MoleculeId] = []

    # Fetches the registered pathways.
    def pathway_ids(self) -> list[str]:
        """Obtains every chosen pathway regardless of its category."""
        return [st_id for ids in self.categories.values() for st_id in ids]

    # Fetches the category of a given pathway, with error management (which shouldn't trigger in any etl run).
    def category_of(self, st_id: str) -> str:
        """Obtains the category the given pathway belongs to."""
        for category, ids in self.categories.items():
            if st_id in ids:
                return category
        raise KeyError(st_id)

@lru_cache
def get_settings() -> Settings:
    return Settings()

# Obtains the catalog from the json file, using the validate method for better error management.
@lru_cache
def get_catalog() -> Catalog:
    with open(get_settings().catalog_file) as file:
        return Catalog.model_validate(load(file))