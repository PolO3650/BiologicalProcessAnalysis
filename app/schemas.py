"""Response models of the API: pathways, reactions, molecules (proteins and others), genes, and ETL and health status.""" 
from typing import Annotated, Literal
from pydantic import AwareDatetime, BaseModel, Field, computed_field

# Human reactome entries' identifier (pathways and reactions), genes and molecules' ids (proteins or others), and link to export pathways and reactions' drawings, but also the link used to show molecules' images.
REACTOME_ID_PATTERN = r"^R-HSA-\d+$"
MOLECULE_ID_PATTERN = r"^(CHEBI:\d+|[A-Z0-9]{6,10}(-\d+)?)$"
ENSEMBL_GENE_PATTERN = r"^ENSG\d{11}$"
REACTOME_EXPORTER = "https://reactome.org/ContentService/exporter"
CHEBI_COMPOUND = "https://www.ebi.ac.uk/chebi/backend/api/public/compound"

# Type declarations: id of reactome entries, molecules and genes, rule to pick the first shown reaction and type of enzymes and molecules, as well as the chromosome possibilities, the sorting options for the hub analysis, the node types for the connection analysis, the paper timeline entity options and the different types of analysis.
ReactomeId = Annotated[str, Field(pattern=REACTOME_ID_PATTERN, examples=["R-HSA-70171"])]
MoleculeId = Annotated[str, Field(pattern=MOLECULE_ID_PATTERN, examples=["P19367"])]
GeneId = Annotated[str, Field(pattern=ENSEMBL_GENE_PATTERN, examples=["ENSG00000156515"])]
EntryRule = Literal["no_predecessor", "first_listed"]
CatalystKind = Literal["protein", "set", "complex"]
MoleculeKind = Literal["protein", "small_molecule"]
ChromosomeKind = Literal["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", 
    "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21", "22", "X", "Y", "MT"]
HubOrder = Literal["pathways", "steps"]
EntityKind = Literal["pathway", "reaction", "protein", "small_molecule", "gene"]
PaperKind = Literal["pathway", "reaction", "protein"]
AnalysisKind = Literal["hubs", "backups-diseases", "papers", "backup-genes", "connection"]
RunStatus = Literal["running", "succeeded", "partial", "skipped", "failed"] # skipped added when the run is not done due to the lack of data changes.
USERNAME_PATTERN = r"^[a-z0-9_]{3,30}$"
Role = Literal["user", "admin"]

# Main class used as a wrapper for the list of pathways' type classification.
class CategoryList(BaseModel):
    """The categories of the stored pathways, in alphabetical order."""
    items: list[str] = Field(examples=[["Energy metabolism", "Genetic information"]])

# Auxiliary class for pathways and reactions.
class PaperCount(BaseModel):
    """Number of papers Reactome cites for one year."""
    year: int = Field(ge=1900, examples=[2019])
    count: int = Field(ge=1, examples=[4])

# Auxiliary class for enzymes in reactions.
class CatalystGroup(BaseModel):
    """Reaction enzyme definition: protein, set (any one member can do the job) or complex (every member works together)."""
    name: str = Field(min_length=1, examples=["glucokinase and hexokinases"])
    kind: CatalystKind
    members: list[MoleculeId] = Field(min_length=1,
        examples=[["P19367", "P52789", "P52790", "P35557", "Q2TB90"]])   

# Main class representing the biological processes as a whole.
class Pathway(BaseModel):
    """A biological process."""
    st_id: ReactomeId
    version: int = Field(ge=1, description="Reactome's element version that goes up when the entry changes")
    name: str = Field(min_length=1, examples=["Glycolysis"])
    summary: str = Field(default="", description="Reactome's explanation of the pathways", 
        examples=["Gluconeogenesis converts mitochondrial pyruvate to cytosolic..."])
    category: str = Field(min_length=1, examples=["Energy metabolism"])
    compartments: list[str] = Field(default=[], examples=[["cytosol"]],
        description="Parts of the cell where the pathways' steps take place")
    entry_steps: list[ReactomeId] = Field(min_length=1)
    entry_rule: EntryRule
    papers_per_year: list[PaperCount] = Field(default=[],
        description="Papers about the pathway and its steps, per year")
    
    @computed_field(description="Pathway diagram url")
    @property
    def diagram_url(self) -> str:
        return f"{REACTOME_EXPORTER}/diagram/{self.st_id}.png"

# Main class representing each step of the biological processes.
class Reaction(BaseModel):
    """One step of a pathway."""
    st_id: ReactomeId
    version: int = Field(ge=1, examples=[7])
    name: str = Field(min_length=1, 
        examples=["HK1,2,3,GCK,HKDC1 phosphorylate Glc to form G6P"])
    summary: str = Field(default="", description="Reactome's explanation of the reaction")
    pathway_ids: list[ReactomeId] = Field(min_length=1, 
        description="Pathways the step belongs to")
    preceding: list[ReactomeId] = Field(default=[], 
        description="Immediate preceding steps (which, for certain cases, can contain ids from reactions outside of the database")
    following: list[ReactomeId] = Field(default=[], 
        description="Immediate following steps from the stored reactions (built from preceding)")
    inputs: list[MoleculeId] = Field(default=[], 
        examples=[["CHEBI:4167", "CHEBI:30616"]])
    outputs: list[MoleculeId] = Field(default=[], 
        examples=[["CHEBI:58225", "CHEBI:456216", "CHEBI:15378"]])
    catalysts: list[CatalystGroup] = Field(default=[], 
        description="Empty when the step needs no enzyme or it is unknown")
    has_backup: bool = Field(default=False,
            description="True if one of its catalysts is a set with more than one member")
    compartments: list[str] = Field(default=[], examples=[["cytosol"]])
    papers_per_year: list[PaperCount] = Field(default=[],
        description="Papers about the reactions per year")
    
    @computed_field(description="Reaction diagram url: inputs, outputs and catalyst")
    @property
    def image_url(self) -> str:
        return f"{REACTOME_EXPORTER}/reaction/{self.st_id}.png"

# Auxiliary class with extra protein information that is not shared with the other molecules.
class ProteinInfo(BaseModel):
    """Extra information about the reaction's proteins."""
    protein_id: str = Field(min_length=6, examples=["P19367"])
    full_name: str = Field(min_length=1, examples=["Hexokinase-1"])
    gene_id: GeneId | None = None
    function: str = Field(default="", description="The protein's function description")
    locations: list[str] = Field(default=[], examples=[["Cytoplasm, cytosol"]])
    length: int = Field(ge=1, examples=[917], description="Number of amino acids")
    diseases: list[str] = Field(default=[], examples=[["Retinitis pigmentosa 79"]])
    disease_variant_count: int = Field(default=0, ge=0, examples=[7],
        description="Number of variants that are linked to a disease")
    papers_per_year: list[PaperCount] = Field(default=[], description="Papers about the proteins per year")
    version: int = Field(ge=1, examples=[264])

    @computed_field(description="Link to the protein's interactive 3D structure web page")
    @property
    def structure_page_url(self) -> str | None:
        return f"https://alphafold.ebi.ac.uk/entry/AF-{self.protein_id}-F1"

# Main class representing the molecules that intervene in biological reactions.
class Molecule(BaseModel):
    """A protein or a small molecule that takes part in pathways' steps."""
    mol_id: MoleculeId
    kind: MoleculeKind
    name: str = Field(min_length=1, examples=["HK1", "ATP"])
    is_common: bool = Field(default=False,
        description="True for common molecules (ATP, ADP, water...), left out of rankings")
    step_count: int = Field(default=0, ge=0, description="Number of stored steps it takes part in")
    pathway_count: int = Field(default=0, ge=0, description="Number of stored pathways it takes part in")
    protein: ProteinInfo | None = Field(default=None, description="Extra protein data, which is null for small molecules")

    @computed_field(description="Link to the drawing of the molecule's structure (null for proteins as they have their own 3D structure page)")
    @property
    def structure_image_url(self) -> str | None:
        if self.kind == "protein":
            return None
        return f"{CHEBI_COMPOUND}/{self.mol_id.split(':')[1]}/structure/?width=300&height=300" # Adds that code that goes after ChEBI.

# Auxiliary class related to the related genes (evolved from the same gene).
class Paralogue(BaseModel):
    """A human gene that resembles another."""
    gene_id: GeneId
    symbol: str | None = Field(default=None, examples=["HK2"])
    identity: float = Field(ge=0, le=100,
        description="Percentage of this gene's protein that is identical to the related one")
    stored: bool = Field(default=False, description="True if the related gene has an entry in the database")

# Main class representing the human genes that codify the pathway's proteins.
class Gene(BaseModel):
    """A human gene."""
    gene_id: GeneId
    version: int = Field(ge=1, examples=[27])
    symbol: str = Field(min_length=1, examples=["HK1"])
    chromosome: ChromosomeKind | None = Field(default=None, examples=["10", "X", "MT"],
        description="The chromosome the gene belongs to (including mitochondrial DNA)")
    length: int = Field(ge=1, examples=[133514], description="Size of the gene in nucleotides")
    proteins: list[MoleculeId] = Field(default=[], description="Stored proteins encoded by this gene")
    paralogues: list[Paralogue] = Field(default=[], description="Related genes in the human genome")
    start: int = Field(ge=1, description="Position of the chromosome where the gene starts, used for the UI drawing")

    @computed_field(description="Link to the gene's page in ensembl")
    @property
    def gene_page_url(self) -> str:
        return f"https://www.ensembl.org/Homo_sapiens/Gene/Summary?g={self.gene_id}"
 
class EtlRun(BaseModel):
    """One execution of an ETL. Stored in the database: it is also the log of the run."""
    run_id: str
    source: str
    status: RunStatus
    force: bool = Field(default=False, description="True if the release check was ignored, used by admin")
    release: str | None = Field(default=None, examples=["99"], description="Release of this run's source")
    started_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    items: int = 0
    fetched: int = 0
    inserted: int = 0
    updated: int = 0
    missing: int = Field(default=0, description="Items the source can't access")
    errors: list[str] = []

class SourceHealth(BaseModel):
    last_run_status: RunStatus | None
    last_checked: AwareDatetime | None = Field(
        description="Last time the source was checked (data up to date, success/skipped).")
    last_changed: AwareDatetime | None = Field(
        description="Last time the stored data changed")
    last_error: str | None
    release: str | None = Field(default=None, description="Release of the stored data")

class Health(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    sources: dict[str, SourceHealth]

# Classes needed for analysis.
# Auxiliary class for the hub analysis: a molecule with only the data the ranking needs.
class Hub(BaseModel):
    """A molecule with its id, name, and number of steps and pathways it participates in."""
    mol_id: MoleculeId
    kind: MoleculeKind
    name: str = Field(examples=["HK1"])
    step_count: int = Field(examples=[12],
        description="Stored steps it takes part in: how much it's used")
    pathway_count: int = Field(examples=[3],
        description="Different pathways it takes part in: how many processes it connects")

# Auxiliary class for the backup analysis containing the data what we need to know about each enzyme.
class EnzymeCoverage(BaseModel):
    """An enzyme's coverage fraction of one and the number of diseases it's linked to."""
    coverage: float = Field(examples=[0.75],
        description="Fraction of one of its steps that other enzymes could also do")
    disease_count: int

# Auxiliary class for the backup analysis: a group of enzymes with a similar coverage.
class CoverageGroup(BaseModel):
    """A group of enzymes with a similar backup coverage."""
    # The two combined define a percentage range.
    min_coverage: float = Field(examples=[50.0])
    max_coverage: float = Field(examples=[75.0])
    enzymes: int # Amount of enzimes per group.
    disease_percentage: float | None = Field(examples=[37.5],
        description="Percentage of enzymes linked to at least one disease") # None accounts for empty groups.
    average_diseases: float | None = Field(examples=[3.6],
        description="Average diseases per enzyme") # None accounts for empty groups.

# Main class for the backup analysis containing all groups, the amount of values without protein data and the source status.
class BackupAnalysis(BaseModel):
    """A collection of results for the backup analysis."""
    groups: list[CoverageGroup]
    without_data: int = Field(description="Number of enzymes left out due to the lack of protein data")
    sources: dict[str, SourceHealth] = Field(description="State and age of the data used") # Information about the source this was extracted from (release, last changed and last run status are the ones we want), we reuse an existing class instead of making a new one.

# Main class for the research timeline analysis, with the element's name, the source status and the paper data.
class PaperEvolution(BaseModel):
    """Papers per year about a pathway, a reaction or a protein."""
    name: str = Field(examples=["Glycolysis"])
    items: list[PaperCount] = Field(description="Years with papers and the amount for each one, in order")
    sources: dict[str, SourceHealth] = Field(description="State and age of the data used") # Information about the source this was extracted from (release, last changed and last run status are the ones we want), we reuse an existing class instead of making a new one.

# Auxiliary class for the backup genes analysis: the protein linked to diseases (id, name and disease amount), the gene that could replace its own, its percentage of similarity and the conclusion (backup or not) based on the acceptance threshold.
class BackupGene(BaseModel):
    """A protein linked to diseases with the gene most similar to its own."""
    protein_id: MoleculeId
    name: str = Field(examples=["HK1"])
    gene_id: GeneId
    disease_count: int = Field(examples=[4])
    most_similar: Paralogue | None = Field(description="The most similar related gene, null if it has none")
    possible_backup: bool = Field(description="True if it's similar enough (based on a threshold).")

# Auxiliary class for the connection finder analysis: one entity of the found path.
class ConnectionStep(BaseModel):
    """An element of the connection path between the two elements provided."""
    kind: EntityKind # Type of node (pathway, reaction, ...).
    entity_id: str = Field(examples=["R-HSA-70171"])
    name: str = Field(examples=["Glycolysis"])
    relation: str | None = Field(examples=["is part of"],
        description="How the previous entity is related to this one (null for the first one)")

# Main class for the connection finder analysis, representing the whole found path.
class Connection(BaseModel):
    """The shortest path between two entities."""
    found: bool
    cutoff: bool = Field(description="True if the depth limit was reached (there could be a longer path)")
    steps: list[ConnectionStep]
    sources: dict[str, SourceHealth] = Field(description="State and age of the data used") # Information about the source this was extracted from (release, last changed and last run status are the ones we want), we reuse an existing class instead of making a new one.

# Class needed for each user's history: any of the analyses, without its result.
class SavedAnalysis(BaseModel):
    """An analysis of the history: which one it was, with what parameters, when it was calculated and when the user ran it."""
    analysis_id: str
    kind: AnalysisKind
    params: dict
    run_at: AwareDatetime = Field(description="Last time the user ran it") # The last time a user wanted to see its value.

# Classes needed for the users and their tokens.
class UserCreate(BaseModel):
    """What a person sends to register."""
    username: str = Field(pattern=USERNAME_PATTERN, examples=["alice"])
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=60, examples=["Alice Smith"]) # Display name added to have more things to modify.

class User(BaseModel):
    """What the API says about a user. The password hash never leaves the server."""
    username: str
    role: Role
    display_name: str = "" # Display name added to have more things to modify.
    created_at: AwareDatetime

class RoleUpdate(BaseModel):
    role: Role

class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until the access token expires")
    role: Role

class RefreshRequest(BaseModel):
    refresh_token: str

class UserUpdate(BaseModel): # Used for user data changes (updates), without role to avoid users making themselves admins.
    """Changes to a profile: only the fields sent are changed."""
    display_name: str | None = Field(default=None, max_length=60)
    password: str | None = Field(default=None, min_length=8, max_length=128)

# Classes needed for the usage statistics of the admin.
class RouteUsage(BaseModel):
    """Requests received by one endpoint."""
    method: str # get, post, ..
    route: str # /----
    requests: int # amount.
    client_errors: int # amount.
    server_errors: int # amount.
    avg_ms: float
    max_ms: float

class UserUsage(BaseModel):
    """Requests made by one user (null for the ones that haven't logged in)."""
    username: str | None 
    requests: int # amount.
    client_errors: int # amount.
    server_errors: int # amount.
    last_seen: AwareDatetime

# Page versions of the previous classes.
class PathwayPage(BaseModel):
    items: list[Pathway]
    total: int
    limit: int
    offset: int

class ReactionPage(BaseModel):
    items: list[Reaction]
    total: int
    limit: int
    offset: int

class MoleculePage(BaseModel):
    items: list[Molecule]
    total: int
    limit: int
    offset: int

class GenePage(BaseModel):
    items: list[Gene]
    total: int
    limit: int
    offset: int

class EtlRunPage(BaseModel):
    items: list[EtlRun]
    total: int
    limit: int
    offset: int

class HubPage(BaseModel):
    items: list[Hub]
    total: int
    limit: int
    offset: int
    sources: dict[str, SourceHealth] = Field(description="State and age of the data used") # Information about the source this was extracted from (release, last changed and last run status are the ones we want), we reuse an existing class instead of making a new one.

class BackupGenePage(BaseModel):
    items: list[BackupGene]
    total: int
    limit: int | None # None means it refers to the whole page.
    offset: int | None # # None means it refers to the whole page.
    without_data: int = Field(description="Amount of proteins left out because their protein or gene data is missing")
    sources: dict[str, SourceHealth] = Field(description="State and age of the data used") # Information about the source this was extracted from (release, last changed and last run status are the ones we want), we reuse an existing class instead of making a new one.

class SavedAnalysisPage(BaseModel):
    items: list[SavedAnalysis]
    total: int
    limit: int
    offset: int

class UserPage(BaseModel):
    items: list[User]
    total: int
    limit: int
    offset: int