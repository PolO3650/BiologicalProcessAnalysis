"""ETL for Reactome: pathways, their reactions, the molecules taking part and the current release (for change detection)."""
from httpx import AsyncClient
from app.config import Settings
from app.etl.sources import fetch
from collections import Counter
from re import fullmatch
from app.schemas import MOLECULE_ID_PATTERN, CatalystGroup, Molecule, PaperCount, Pathway, Reaction

# Constant dictionary that maps the catalyst kinds defined in reactome to the ones the project's reaction class actually uses.
CATALYST_KINDS = {"EntityWithAccessionedSequence": "protein",
    "DefinedSet": "set", "CandidateSet": "set", "Complex": "complex"}

# Functions that call fetch directly from reactome (extract).
# Auxiliary method that converts the http response ("[....]") from str to list format.
def parse_id_list(text: str) -> list[str]:
    """Converts the response string into a list of reactions (ids)."""
    values = text.strip()[1:-1] # Removes the response's "[" and "]", and a possible new line ("\n").
    return [item.strip() for item in values.split(",")] # strip removes spaces between the list values (x, y, ...).

# Fetches the current release (str) for change detection (skipped if no changes occurred).
async def reactome_release(http: AsyncClient, settings: Settings) -> str:
    """Obtains the current Reactome release (plain string, version number)."""
    url = f"{settings.processes_url}/data/database/version"
    response = await fetch(http, settings, url, settings.reactome_request_pause_s)
    return response.text.strip() # We remove a possible new line ("\n").

# Fetches the data (dict) of a given pathway or reaction (their ids have the same structure).
async def reactome_entry(http: AsyncClient, settings: Settings, st_id: str) -> dict:
    """Obtains the data of a pathway or a reaction in dictionary form."""
    url = f"{settings.processes_url}/data/query/enhanced/{st_id}"
    response = await fetch(http, settings, url, settings.reactome_request_pause_s)
    return response.json()

# Fetches the data (list) of all the reactions (ids) of a given pathway, using an auxiliary method for list transformation.
async def reactome_reaction_ids(http: AsyncClient, settings: Settings, pathway_id: str) -> list[str]:
    """Obtains the IDs of every pathway's reaction inside a pathway (sub-pathways included, which will be simplified later), in list form."""
    url = f"{settings.processes_url}/data/pathway/{pathway_id}/containedEvents/stId" # This endpoint already provides the reactions of the subpathways found as pathways steps, simplifying the code later on.
    response = await fetch(http, settings, url, settings.reactome_request_pause_s)
    return parse_id_list(response.text)

# Fetches the data (list) of all the reactions' participants through their reaction id. 
async def reactome_reaction_participants(http: AsyncClient, settings: Settings, reaction_id: str) -> list[dict]:
    """Obtains every participant of a reaction using the reaction's id, identified with its reference IDs (UniProt or ChEBI)."""
    url = f"{settings.processes_url}/data/participants/{reaction_id}"
    response = await fetch(http, settings, url, settings.reactome_request_pause_s)
    return response.json()

# Functions that work with the extracted data and change it into a suitable format (transform).
# Fetches the id of an item input: it handles two cases, as if an item shows up in a reactome response body (content) more than once, the full item (continues below)
# is only written the first time: the others, its just the id. It also does it to avoid the query going too deep level-wise (this happens, for example, with the catalysts).
def db_id(item: dict | int) -> int:
    """Extracts the id of an input if it's the whole object, or returns it as it is if its just the id, to adapt to the reactome's response behaviour."""
    return item if isinstance(item, int) else item["dbId"]

# Fetches the molecule id from a participant input: it completes the molecules id format with CHEBI and ignores the variants focusing on the main id for the proteins.
def to_molecule_id(participant_reference: dict) -> str | None:
    """Obtains the generic molecule id ignoring variants (proteins) or adding the CHEBI prefix (other molecules)"""
    # Case when the participant is a small molecule: the CHEBI prefix gets added.
    if participant_reference["schemaClass"] == "ReferenceMolecule":
        mol_id = f"CHEBI:{participant_reference['identifier']}"
    # Case when the participant is a protein: the variant gets ignored, only the main id gets extracted.
    else:
        mol_id = participant_reference["identifier"]
    # The model only accepts proteins or small molecules, otherwise returns None (simplifies the model).
    return mol_id if fullmatch(MOLECULE_ID_PATTERN, mol_id) else None

# Auxiliary method that obtains the list of real ids from the input or output lists using the molecules dictionary obtained earlier in the reactions method avoiding repeats with dict and list castings (maintaining the original order).
def molecules_of(items: list, molecules: dict[int, list[str]]) -> list[str]:
    """Obtains the list of the real molecule ids from the list of inputs or outputs from reactions without repeats (molecules showing more than once in the reaction equation make the molecule repeat itself here)."""
    # Entities that aren't proteins or small molecules (ChEBI), OtherEntity in reactome, dont show up in the participants, so they're skipped thanks to the default value instead of crashing.
    ids = [mol_id for item in items for mol_id in molecules.get(db_id(item), [])]
    return list(dict.fromkeys(ids))

# Auxiliary method that extracts the version of the pathway/reaction from the field combining the id and the release, separated by a single dot.
def version_of(entry_json: dict) -> int:
    """Obtains the version number written at the end of the entry's id."""
    return int(entry_json["stIdVersion"].rsplit(".", 1)[1])

# Auxiliary method that recursively finds the year of every paper in a response, because reactome only fully writes a paper the first time it shows up, and just uses its id in the other places, which can come before the article reference part.
def years_by_paper(event_data: dict | list) -> dict[int, int]:
    """Obtains the year of every paper found in the response, keyed by the paper's dbId, pairing both values, by recursively exploring the dictionary structure of the event response."""
    years = {}
    if isinstance(event_data, dict):
        # A dictionary can be the first time the article is referenced, so if both fields exist inside we can store the data, otherwise we continue exploring through the dictionary fields with recursive calls.
        if "dbId" in event_data and event_data.get("year"):
            years[event_data["dbId"]] = event_data["year"]
        else:
            for value in event_data.values():
                years.update(years_by_paper(value)) # Update merges dictionaries, either if they have new values or are empty.
    elif isinstance(event_data, list):
        #  A list can also contain the first reference to a paper (inside a dictionary) so we also explore inside, and the cases with single values inside will end at the next recursive call.
        for value in event_data:
            years.update(years_by_paper(value))
    # Anything that isn't a list or a dictionary can't have a year so it's a base case and we return the empty dictionary.
    return years

# Auxiliary method that counts how many papers per year were published for the reactions/pathways, first through a counter dictionary and then converting it to a list of schema objects.
def papers_of(event_json: dict) -> list[PaperCount]:
    """Obtains the number of papers about a pathway or a reaction per year, sorted by year."""
    # Builds a dictionary with the ids and the dates of all the papers present in the response, as there can be cases where inside the literature references only an id is present instead of the whole information.
    paper_years = years_by_paper(event_json)
    # Builds a year dictionary from the literature reference values, skipping anything that's not a paper, building a year list that in turn gets turned into a counter, completing the missing information with the dictionary obtained in the first step.
    years = Counter(paper_years[db_id(reference)] for reference 
        in event_json.get("literatureReference", []) if db_id(reference) in paper_years)
    # Sorts the years list from the counter and creates the paper count objects from it.
    return [PaperCount(year=year, count=count) for year, count in sorted(years.items())]

# Auxiliary function that puts every molecule involved in a reaction (inputs, outputs and catalyst members) into a single list without repeats.
def reaction_molecules(reaction: Reaction) -> list[str]:
    """Obtains a distinct id list of all the molecules taking part in a reaction."""
    members = [mol_id for group in reaction.catalysts for mol_id in group.members] # Flattens the catalyst structure (proteins).
    return list(dict.fromkeys(reaction.inputs + reaction.outputs + members)) # Merges and avoids repeats maintaining insertion order.

# Auxiliary function that builds the molecules names from its displayName data field.
def molecule_name(molecule_info: dict) -> str:
    """Obtains the name of a given molecule acting differently if the molecule is a protein or another type of molecule."""
    display_name = molecule_info["displayName"]
    # If it's not a protein, the name is before its id, inside[], so we get what comes right before.
    if molecule_info["schemaClass"] == "ReferenceMolecule": 
        return display_name.rsplit("[", 1)[0].strip()
    # Otherwise its a protein, and the name comes after Uniprot:id, next to a space, and we also control the case when it has no name after that.
    return display_name.split(" ", 1)[1] if " " in display_name else display_name

# Builds a pathway through the api output with all the fields defined in the class.
def to_pathway(pathway_json: dict, reactions: list[Reaction], category: str) -> Pathway:
    """Obtains a pathway from its entry and its reactions (following reactome's order)."""
    # Calculates the entry steps, those reactions that have no predecessor at all, or no predecessor amongst the pathway's reactions.
    own_ids = {reaction.st_id for reaction in reactions}
    entry_steps = [reaction.st_id for reaction in reactions
        if not any(previous in own_ids for previous in reaction.preceding)]
    # Entry rule becomes no predecessor unless the pathway is a cycle (like Krebs' cycle), in which case the entry rule changes and the first reaction that reactome lists becomes the entry step.
    entry_rule = "no_predecessor"
    if not entry_steps:
        entry_steps = [reactions[0].st_id]
        entry_rule = "first_listed"
    # Combines all the reactions' paper counts with the pathway's ones, using the year as a key and a counter to use zero as defaults.
    total_paper_counts = Counter()
    for paper in papers_of(pathway_json):
        total_paper_counts[paper.year] += paper.count
    for paper in [paper for reaction in reactions for paper in reaction.papers_per_year]:
        total_paper_counts[paper.year] += paper.count
    
    # Builds the pathway object using the information calculated previously or doing new calculations here.
    return Pathway(
        st_id=pathway_json["stId"],
        version=version_of(pathway_json),
        name=pathway_json["displayName"],
        summary=pathway_json["summation"][0]["text"] if pathway_json.get("summation") else "",
        category=category, # Provided as a parameter (obtained from catalog.json).
        compartments=[compartment["displayName"] for compartment in pathway_json.get("compartment", [])], # Empty protects against missing compartment fields.
        entry_steps=entry_steps,
        entry_rule=entry_rule,
        papers_per_year=[PaperCount(year=year, count=count) for year, count in sorted(total_paper_counts.items())]) # Sort again (pathways papers aren't sorted) and build the list of objects the same way as as the papers of function does.

# Builds a reaction through the api output with all the fields defined in the class, leaving following empty to be filled later on. 
def to_reaction(reaction_json: dict, participants: list[dict], pathway_ids: list[str]) -> Reaction:
    """Obtains a reaction from its enhanced entry (it has more information) and its participants."""
    # Obtains a dictionary of molecules mapping the participant id to the actual id of the molecule or the list of ids if it's a protein complex/set, and discards possible None values.
    entities = {participant["peDbId"]: participant for participant in participants}
    molecules = {}
    for participant_id, participant in entities.items():
        ids = [to_molecule_id(ref) for ref in participant["refEntities"]]
        molecules[participant_id] = [mol_id for mol_id in ids if mol_id]

    # Handles the catalysts of the reaction (can be more than one, hence the loop).
    catalysts = []
    for activity in reaction_json.get("catalystActivity", []):
        # Avoid malformed data problems (a reaction with a catalyst but then doesn't list enzymes), or an activity written in another place earlier in the response (rare, done to avoid loops).
        if not isinstance(activity, dict) or "physicalEntity" not in activity:
            continue
        # Obtains the id and the body of the enzyme involved (it could be whole or just the id here) and complements it with the molecule data from the previous step.
        participant_id = db_id(activity["physicalEntity"])
        enzyme = entities.get(participant_id)
        # Makes sure the enzyme is of one the types accepted and that it has components registered, creating the catalyst group afterwards, skipping unexpected fields that aren't in participants.
        if enzyme and enzyme["schemaClass"] in CATALYST_KINDS and molecules[participant_id]:
            catalysts.append(CatalystGroup(name=enzyme["displayName"], kind=
                CATALYST_KINDS[enzyme["schemaClass"]], members=molecules[participant_id]))

    # Builds the reaction object using the information calculated previously or doing new calculations here.
    return Reaction(
        st_id=reaction_json["stId"],
        version=version_of(reaction_json),
        name=reaction_json["displayName"],
        summary=reaction_json["summation"][0]["text"] if reaction_json.get("summation") else "", # Default added, "", if it's missing, which can happen.
        pathway_ids=pathway_ids, # Comes from a different part of the etl code.
        preceding=[event["stId"] if isinstance(event, dict) else f"R-HSA-{event}" for event in reaction_json.get("precedingEvent", [])], # It can be empty hence the default in get, and if its repeated, the event will only be the number, so we build the id ourselves.
        inputs=molecules_of(reaction_json.get("input", []), molecules), # There are rare cases without inputs.
        outputs=molecules_of(reaction_json.get("output", []), molecules), # There are rare cases without outputs.
        catalysts=catalysts,
        has_backup=any(group.kind == "set" and len(group.members) > 1 for group in catalysts), # There's backup only if there's a set of enzymes, which implies that there's more than one protein listed, but sometimes sets can only have one member, which would mean they don't have backup. 
        compartments=[compartment["displayName"] for compartment in reaction_json.get("compartment", [])], # Empty protects against missing compartment fields.
        papers_per_year=papers_of(reaction_json))

# Builds a list of molecules through the reaction participants' api output with all the fields defined in the class, except the protein information, which will be added later on.
def to_molecules(participants: list[dict], reactions: list[Reaction], common: set[str]) -> list[Molecule]:
    """Obtains every molecule involved in at least one of the given reactions, with its counts used for further analytics."""
    # Accumulates all distinct molecules from all the reactions, skipping the ones that aren't proteins or the small molecule kind (CHEBI), storing the kind for later as well.
    found = {}
    for participant in participants:
        for reference in participant["refEntities"]:
            mol_id = to_molecule_id(reference)
            if mol_id and mol_id not in found:
                kind = "small_molecule" if reference["schemaClass"] == "ReferenceMolecule" else "protein"
                found[mol_id] = (kind, molecule_name(reference))

    # Counts how many reactions a molecule shows up, and also build up the pathways ids every molecule shows up in a set to count the final amount afterwards.
    step_counts, pathways = Counter(), {}
    for reaction in reactions:
        for mol_id in reaction_molecules(reaction):
            step_counts[mol_id] += 1
            pathways.setdefault(mol_id, set()).update(reaction.pathway_ids)

    # Builds the list of molecules object using the information calculated previously or doing new calculations here, considering only input, output or enzyme molecules.
    return [Molecule(mol_id=mol_id, kind=kind, name=name, is_common=mol_id in common, step_count=step_counts[mol_id], # common comes from the catalog.json
        pathway_count=len(pathways[mol_id])) for mol_id, (kind, name) in found.items() if step_counts[mol_id]] # Molecules without step counts are excluded (regulators, ...) and for the pathway counts we are only interested in the count, not the pathways themselves.