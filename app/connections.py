"""Connection finder: the graph of all the stored entities, and the search of the shortest path between two of them (BFS), based on a previous practice's code."""
from collections import deque
from dataclasses import dataclass
from app.etl.reactome import reaction_molecules
from app.schemas import ConnectionStep, Gene, Molecule, Pathway, Reaction

# Class (dataclass, no constructor needed, but no pydantic checks) that represents an entity reached by the search, storing where we came from so that we can rebuild the path later, how they're related for the user message, and how deep we went to find the node.
@dataclass
class Node:
    entity_id: str
    parent: "Node | None" = None
    relation: str | None = None
    depth: int = 0

# Class that holds all the entities in memory, divided by types and keyed by id, to get the neighbours of any of them without asking the database each time.
class Graph:
    def __init__(self, pathways: list[Pathway], reactions: list[Reaction],
        molecules: list[Molecule], genes: list[Gene]) -> None:
        self.pathways = {pathway.st_id: pathway for pathway in pathways}
        self.reactions = {reaction.st_id: reaction for reaction in reactions}
        self.molecules = {molecule.mol_id: molecule for molecule in molecules}
        self.genes = {gene.gene_id: gene for gene in genes}
        self.molecule_reactions = {} # We need this to get the reactions each molecule is in, but we don't have it stored so we build it getting the molecules for every reaction and building the required dictionary. 
        for reaction in reactions:
            for mol_id in reaction_molecules(reaction):
                self.molecule_reactions.setdefault(mol_id, []).append(reaction.st_id)

    # Method that allows in checks for instances of this class (value in graph), used in the analytics endpoint code.
    def __contains__(self, entity_id: str) -> bool:
        return any(entity_id in group for group in (self.pathways, self.reactions, self.molecules, self.genes))

    # Method that allows us to detect if we are dddealing with a common molecule.
    def is_common(self, entity_id: str) -> bool:
        return entity_id in self.molecules and self.molecules[entity_id].is_common

    # Fetches the neighbours of an entry, which depend on the its type (explaining the if-elif chain), and all of them come with the text of its relation, needed for the message display.
    def neighbours(self, entity_id: str) -> list[tuple[str, str]]:
        # If it's a gene the neighbours are its paralogues and the proteins it encodes.
        if entity_id in self.genes:
            gene = self.genes[entity_id]
            found = ([(mol_id, "encodes") for mol_id in gene.proteins]
                + [(paralogue.gene_id, "is a paralogue of") for paralogue in gene.paralogues])
        # If it's a molecule, the neighbours are the reactions, and for proteins, their gene too.
        elif entity_id in self.molecules:
            molecule = self.molecules[entity_id]
            found = [(st_id, "takes part in") for st_id in self.molecule_reactions.get(entity_id, [])]
            if molecule.protein and molecule.protein.gene_id:
                found.append((molecule.protein.gene_id, "is encoded by"))
        # If it's a reaction, the neighbours can be either the preceding or following steps, its inputs, outputs or catalysts, and even the pathway they belong to,
        elif entity_id in self.reactions:
            reaction = self.reactions[entity_id]
            found = ([(st_id, "is followed by") for st_id in reaction.following]
                + [(st_id, "comes after") for st_id in reaction.preceding]
                + [(mol_id, "consumes") for mol_id in reaction.inputs]
                + [(mol_id, "produces") for mol_id in reaction.outputs]
                + [(mol_id, "is catalysed by") for group in reaction.catalysts for mol_id in group.members]
                + [(st_id, "is part of") for st_id in reaction.pathway_ids])
        else: # If it's a pathway, the only neighbours are the entry steps.
            found = [(st_id, "starts with") for st_id in self.pathways[entity_id].entry_steps]
        # Some paralogues and preceding steps aren't stored (they reference things outside the database), so we can't go through them: we don't return them in the neighbour list.
        return [(neighbour, relation) for neighbour, relation in found if neighbour in self]

    # Converts a node into the class that will be returned by the api, setting the kind and name attributes depending on the node's entity and everything else from the node directly (connection step is every step of the found path).
    def to_step(self, node: Node) -> ConnectionStep:
        if node.entity_id in self.genes:
            kind, name = "gene", self.genes[node.entity_id].symbol or node.entity_id
        elif node.entity_id in self.molecules:
            kind, name = self.molecules[node.entity_id].kind, self.molecules[node.entity_id].name
        elif node.entity_id in self.reactions:
            kind, name = "reaction", self.reactions[node.entity_id].name
        else:
            kind, name = "pathway", self.pathways[node.entity_id].name
        return ConnectionStep(kind=kind, entity_id=node.entity_id, name=name, relation=node.relation)

# Performs a Breadth-first search (BFS): as it explores a level fully before the next one, the first path that reaches the goal from the start is the shortest one.
def find_connection(graph: Graph, start: str, goal: str, max_depth: int,
    include_common: bool) -> tuple[Node | None, bool]:
    """Returns the goal's node (None if it wasn't found) and if the search was cut by the depth limit."""
    if start == goal: # Silly case where both ends match.
        return Node(start), False
    # The fringe is a queue (to go in depth order) and a set (to check instantly if something is already in it) both in different structures.
    fringe, in_fringe, explored = deque([Node(start)]), {start}, set()
    cutoff = False
    # We keep exploring until we hit the cutoff or we have explored everything, extracting nodes from the fringe (popleft for deques, remove for sets) and adding them to the explored set.
    while fringe:
        node = fringe.popleft()
        in_fringe.remove(node.entity_id)
        explored.add(node.entity_id)
        # We don't explore further than the limit, even though there could be a solution past it.
        if node.depth == max_depth:
            cutoff = True
            break
        # We obtain all the neighbours but we only put them in the deque if we haven't explored them yet or we weren't going to (they aren't inside the fringe set). 
        for neighbour, relation in graph.neighbours(node.entity_id):
            if neighbour in explored or neighbour in in_fringe:
                continue
            # Common ones can be a goal, and once we found it we can exit, we have the solution.
            child = Node(neighbour, node, relation, node.depth + 1)
            if neighbour == goal:
                return child, False
            if graph.is_common(neighbour) and not include_common: # Common molecules would connect everything, so we exclude them by default unless the user tells us otherwise.
                continue
            # We add the neighbours in the fringes structures to explore their neighbours later.
            fringe.append(child)
            in_fringe.add(neighbour)
    return None, cutoff

# Builds the connection path backwards (from the goal tracing the parts to the start), and then reverses the result.
def rebuild_path(graph: Graph, node: Node | None) -> list[ConnectionStep]:
    steps = []
    while node is not None:
        steps.append(graph.to_step(node))
        node = node.parent
    return steps[::-1]