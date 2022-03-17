import AutoRPE.UtilsRPE.Getter as Getter
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import networkx as nx


def create_nodes(variables, graph):
    for v in variables:
        try:
            graph[v.hash_id]
        except KeyError:
            dim = v.dimension if v.dimension is not None else 0
            graph.add_node(v.hash_id,
                           dimension=dim,
                           name=v.name,
                           routine=v.procedure.name,
                           module=v.procedure.module.name,
                           intent=str(v.intent),
                           external=str(v.is_used_in_external),
                           type=v.type)


def create_edges(argument, dummy, graph):
    v1, v2 = argument, dummy
    dim = v1.dimension if v1.dimension is not None else 0
    graph.add_edge(v1.hash_id, v2.hash_id,
                   routine=str(v2.procedure.name),
                   kind=str(v2.intent),
                   weight=1 + dim / 4.
                   )


def track_dependencies(vault, graph, var_type):
    total = len(vault.modules)

    for subprogram_name in vault.dictionary_of_calls:
        for call in vault.dictionary_of_calls[subprogram_name]:
            # Get arguments, that have intent out/inout and are real
            node = [[a.variable, d] for d, a in zip(call.dummy_arguments, call.arguments)
                    if d.intent in ['out', 'inout'] and d.type in var_type]
            # From the argument, get the variable that is bound
            for arg, dummy_var in node:
                # Create nodes
                create_nodes([arg, dummy_var], graph)
                # Add edges
                create_edges(arg, dummy_var, graph)

    for module_index, module in enumerate(vault.modules):
        print("\rTracking dependencies %i/%i  %20s" % (module_index + 1, total, module.name), end="")
        for line_info in module.line_info:
            # Returns all var_type variables find in line and corresponding dummy argument
            node = Getter.get_pointer_assignment(line_info.unconditional_line, vault, line_info.block, var_type)
            if node:
                # From the argument, get the variable that is bound
                for ptr, target in node:
                    # Create nodes
                    create_nodes([ptr, target], graph)
                    # Add edges
                    create_edges(ptr, target, graph)


def propagate_dependencies(vault, graph_name=None, var_type=VariablePrecision.real_id):

    # Creates a graph to be filled
    graph = nx.DiGraph()

    # Track dependencies
    track_dependencies(vault, graph, var_type)

    variables_in_graph = [v for v in vault.variables if v.hash_id in graph.nodes]
    var_dict = {}

    for v in variables_in_graph:
        var_dict[v.hash_id] = v
    undirected_graph = graph.to_undirected()

    # If a name has been specified, save the graph to disk
    if graph_name:
        nx.write_graphml(undirected_graph, graph_name + '.graphml')

    # Stores info about these dependencies into the vault
    for v in variables_in_graph:
        cc = nx.node_connected_component(undirected_graph, v.hash_id)
        try:
            v.same_as = [var_dict[n].hash_id for n in cc]
        except KeyError:
            raise KeyError

