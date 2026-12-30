from pytest import fixture, mark

# Constants used for the analysis test: two pathways, some small molecules and common molecules, the one that isn't connected to anything and the proteins (mock values) with their names in the constant dictionary (and lengths and diseases for the enzymes).
P1, P2 = "R-HSA-100", "R-HSA-200"
GLUCOSE, G6P, F6P, FBP, DHAP, GAP = "CHEBI:4167", "CHEBI:58225", "CHEBI:57634", "CHEBI:32966", "CHEBI:57642", "CHEBI:59776"
ATP, ADP, WATER, PHOSPHATE, CAFFEINE = "CHEBI:30616", "CHEBI:456216", "CHEBI:15377", "CHEBI:43474", "CHEBI:27732"
A, B, C, D = "P00001", "P00002", "P00003", "P00004"
NAMES = {GLUCOSE: "Glucose", G6P: "Glucose 6-phosphate", F6P: "Fructose 6-phosphate", FBP: "Fructose 1,6-bisphosphate",
    DHAP: "Dihydroxyacetone phosphate", GAP: "Glyceraldehyde 3-phosphate", ATP: "ATP", ADP: "ADP", WATER: "Water",
    PHOSPHATE: "Phosphate", CAFFEINE: "Caffeine", A: "Enzyme A", B: "Enzyme B", C: "Enzyme C", D: "Enzyme D"}
LENGTHS = {A: 146, B: 213, C: 158, D: 179}
DISEASES = {A: 2, B: 0, C: 1, D: 0}

# Method that mocks a reaction in json format, accepted by the database, with the only the required fields (version, name, pathway and catalysts slightly simplified for the tests).
def step(number: int, pathway: str, enzymes: list[str], inputs: list[str] = [], outputs: list[str] = []) -> dict:
    backup = len(enzymes) > 1 # Decides if we have a set of enzimes or one (for this, we skip complexes).
    return {"st_id": f"R-HSA-{number}", "version": 1, "name": f"step {number}", "pathway_ids": [pathway], # The name is derived from the number and only one pathway has each reaction.
        "inputs": inputs, "outputs": outputs, "has_backup": backup, "participants": [*inputs, *outputs, *enzymes], # We unpack the lists of inputs, outputs and enzymes to combine them into the participants.
        "catalysts": [{"name": "enzyme", "kind": "set" if backup else "protein", "members": enzymes}]}

# Method that mocks a protein in json format, accepted by the database, with only the required fields (simplifying version, gene id and diseases for the tests).
def protein(mol_id: str, mol_name: str, length: int, diseases: int) -> dict:
    return {"mol_id": mol_id, "kind": "protein", "name": mol_name, "is_common": False, "protein": {"protein_id": mol_id,
        "full_name": mol_name, "length": length, "version": 1, "gene_id": None, "diseases": [f"disease {i}" for i in range(diseases)]}}

# Method that mocks a small molecule in json format, accepted by the database, with only the required information, leaving defaults empty.
def small(mol_id: str, mol_name: str, common: bool = False) -> dict:
    return {"mol_id": mol_id, "kind": "small_molecule", "name": mol_name, "is_common": common}

@fixture
def example(db):
    """Inserts two mock pathways small enough so that the results can be calculated easily."""
    db.pathways.insert_many([{"st_id": st_id, "version": 1, "name": st_id, "category": "test",
        "entry_steps": [first], "entry_rule": "no_predecessor"} for st_id, first in ((P1, "R-HSA-1"), (P2, "R-HSA-5"))]) # We select arbitrary entry steps for the pathways, both in the test category (these mock values are inspired by glycolisis).
    db.reactions.insert_many([
        step(number=1, pathway=P1, enzymes=[A, B], inputs=[GLUCOSE, ATP], outputs=[G6P, ADP]), # We have an enzyme set here.
        step(number=2, pathway=P1, enzymes=[C], inputs=[G6P], outputs=[F6P]),
        step(number=3, pathway=P1, enzymes=[D], inputs=[F6P, ATP], outputs=[FBP, ADP]),
        step(number=4, pathway=P1, enzymes=[A], inputs=[FBP], outputs=[DHAP, GAP]),
        step(number=5, pathway=P2, enzymes=[B], inputs=[G6P, WATER], outputs=[GLUCOSE, PHOSPHATE])])
    db.molecules.insert_many([protein(A, NAMES[A], LENGTHS[A], DISEASES[A]), protein(B, NAMES[B], LENGTHS[B], DISEASES[B]), 
        protein(C, NAMES[C], LENGTHS[C], DISEASES[C]), protein(D, NAMES[D], LENGTHS[D], DISEASES[D]), # * unpacks so the comprehension list's elements are listed one by one after the protein entries for the insert method.
        *(small(mol_id, NAMES[mol_id]) for mol_id in (GLUCOSE, G6P, F6P, FBP, DHAP, GAP, CAFFEINE)), # Caffeine isn't in any step, on purpose, for the connection analysis.
        *(small(mol_id, NAMES[mol_id], common=True) for mol_id in (ATP, ADP, WATER, PHOSPHATE))])

@mark.usefixtures("example")
def test_connection_finds_the_shortest_path(client):
    def search(goal: str, **params) -> dict: # Auxiliary function that runs the analysis through the endpoint, and uses params (kwargs, builds a dictionary with the passed parameters after goal and passes them to the endpoint, useful to try different parameter configurations).
        return client.get("/analytics/connection", params={"start": GLUCOSE, "goal": goal, **params}).json()
    path = search(C) # C is connected to glucose one way or another, they belong to the same pathway: we build the path below: they are connected through the first and second reactions, glucose becomes G6P and C catalyzes the next step.
    assert path["found"] and [element["entity_id"] for element in path["steps"]] == [GLUCOSE, "R-HSA-1", G6P, "R-HSA-2", C]
    # Steps 1 and 3 both use ATP: going through it is shorter, but it says less, so by default it isn't used.
    assert len(search(D)["steps"]) == 7 # Glucose and D are also connected, the belong to the same pathway.
    cutoff_test = search(D, max_depth=5)
    assert cutoff_test["cutoff"] and not cutoff_test["found"] and cutoff_test["steps"] == [] # With a lower cutoff it fails, as the first one is the minimum solution.
    assert len(search(D, include_common=True)["steps"]) == 5 # As both step 1 and 3 use ATP, using it allows the path to reach step 4, where D is, faster.
    nothing = search(CAFFEINE)
    assert not nothing["cutoff"] and not nothing["found"] and nothing["steps"] == [] # Caffeine isn't involved anywhere.
    assert search(ATP)["found"] # Even though common molecules are skipped, they can be searched as goals.
    assert search(C) == path # Idempotency check
    assert client.get("/users/admin/history").json()["total"] == 6 # Search C, D without and with common, the cutoff version, ATP and search caffeine: the second search C isn't recalculated, and it only shows up once in the history.

@mark.usefixtures("example")
def test_backups_and_diseases(client):
    # Backups-diseases analysis for P1: A has a backup in 1 of 2 steps (50%), B in just 1 (100%), and C and D, in none (0%), so we build 4 groups to spread the enyzymes with predictable behaviour.
    result = client.get("/analytics/backups-diseases", params={"pathway_id": P1, "groups": 4}).json()
    groups = [(group["enzymes"], group["disease_percentage"], group["average_diseases"]) for group in result["groups"]]
    # C and D are alone in the first group [0-0.25), only one of them has linked diseases (50%), and only one (0.5 average), no one is in the second group [0.25-0.5), A is in the third group [0.5-0.75), and B, in the fourth [0.75-1], as they are alone, the average and disease in group presence depends only on themselves (A has 2 diseases associated, and B, 0).
    assert groups == [(2, 50.0, 0.5), (0, None, None), (1, 100.0, 2.0), (1, 0.0, 0.0)]
    # With both pathways, B also works alone in P2, so it goes down to 50% and joins A, making the disease % also 50% and the average 1.
    result = client.get("/analytics/backups-diseases", params={"groups": 4}).json()
    assert [g["enzymes"] for g in result["groups"]] == [2, 0, 2, 0]
    assert result["groups"][2]["disease_percentage"] == 50.0
    assert result["groups"][2]["average_diseases"] == 1.00
    assert client.get("/analytics/backups-diseases", params={"pathway_id": "R-HSA-999"}).status_code == 404 # Non-existent pathway, the analysis needs to fail.

@mark.parametrize("url", [
    "/analytics/connection?start=CHEBI:4167&goal=P00001&max_depth=0", # Max depth should be at least one.
    "/analytics/connection?start=CHEBI:4167", # End is mandatory.
    "/analytics/hubs?limit=1000", # The limit is too big. 
    "/analytics/hubs?sort_by=name", # Invalid parameter for sort_by.
    "/analytics/backups-diseases?groups=1", # Groups should be at least 2 (or it would be useless).
    "/analytics/backups-diseases?pathway_id=glycolysis", # Invalid pathway id.
    "/analytics/backup-genes?min_identity=20", # Minimum similarity has to be at least 50%.
    "/analytics/backup-genes?min_identity=high", # Minimum similarity has to be a number.
    "/analytics/papers?kind=gene&element_id=ENSG00000156515", # The paper analysis can't be done with genes.
    "/analytics/papers?kind=pathway&element_id=R-HSA-100&start_year=2020&end_year=2010"]) # The start year should never be greater than the ending year (null range).
def test_invalid_parameters_are_422(client, url):
    # Parameter verification test.
    response = client.get(url)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str) # One error format, unified.