from os import listdir
from os.path import isfile, join
from AutoRPE.UtilsRPE.Functions import calls_to_routines, calls_to_functions, \
    is_pointer_assignment, get_pointer_target, is_keyword_argument, is_a_number, \
    find_called_routine, find_call_arguments, find_called_function, \
    type_of_contents, dimension_of_contents, retrieve_variable, in_which_block, clean_contents, \
    match_argument_info_and_interface
from AutoRPE.UtilsRPE.Classes import Current_block, ReadSourceFile, Interface
from AutoRPE.UtilsRPE.Error import PointerTarged, ProcedureNotFound
import warnings
import networkx as nx


def track_dependencies(path_to_model_sources, vault, graph):
    # Find files in sources
    all_sources = [f for f in listdir(path_to_model_sources) if
                   isfile(join(path_to_model_sources, f)) and f.count(".f90")]
    # Process Sources!
    total = len(all_sources)
    for index, filename in enumerate(all_sources):
        print("\rTracing dependencies %i/%i  %20s" % (index + 1, total, filename), end="")
        track_dependencies_in_file(join(path_to_model_sources, filename), vault, graph)


def create_nodes(variables, graph):
    for v in variables:
        try:
            graph[var_identifier(v)]
        except KeyError:
            dim = v.dimension if v.dimension is not None else 0
            graph.add_node(var_identifier(v),
                           dimension=dim,
                           routine=str(v.routine.name),
                           module=str(v.routine.module.name),
                           intent=str(v.intent),
                           type=str(v.type))


def create_edges(argument, dummy, graph):
    v1, v2 = argument, dummy
    dim = v1.dimension if v1.dimension is not None else 0
    graph.add_edge(var_identifier(v1), var_identifier(v2),
                   routine=str(v2.routine.name),
                   kind=str(v2.intent),
                   weight=1 + dim / 4.
                   )


def create_type_combinations(case_types):
    """
    Given a list of variable types, it creates all the possible combinations casting real types.
    :param case_types: list of variable types
    :return: list of all the possible variations of variable types
    """
    # TODO: In some cases a big number of arguments can make this approach crash. Here we add a security check.
    if len(case_types) > 10:
        raise AssertionError("Too much arguments to use a combinatorial approach.")
    import itertools
    real_types = ["single", "double"]
    syn_types = ["real" if x in real_types else x for x in case_types]

    number_of_reals = syn_types.count("real")

    a = ["single", "double"] * number_of_reals
    combinations = list(set(itertools.permutations(a, number_of_reals)))

    new_types = []
    for comb in combinations:
        comb_types = syn_types[:]
        for i in range(number_of_reals):
            comb_types[comb_types.index("real")] = comb[i]
        new_types.append(comb_types)
    return new_types


def manage_loc_exception(called_arguments, vault, routine):
    # When we have a mpp_XXXloc exception instead of linking arguments with dummies we'll link the arguments together
    called_vars = []
    for arg in called_arguments:
        try:
            var = retrieve_variable(arg, routine=routine, vault=vault)
            called_vars.append(var)
        except AssertionError:
            continue
    argument_variables = []
    dummies = []
    for index1 in range(len(called_vars)):
        for index2 in range(index1 + 1, len(called_vars)):
            argument_variables.append(called_vars[index1])
            dummies.append(called_vars[index2])
    return argument_variables, dummies


# Scan the line to retrieve all real numbers used in routine calls or pointers assignation, and corresponding targets
def retrieve_real_in_line(line, vault, current_block, check=False):
    # Vectors to store return values
    all_var = []
    all_dummy_var = []

    # If check mode, returns procedures to fix and their arguments
    procedure_tf = []
    arguments_proc_tf = []
    argument_index_tf = []
    dummy_var_type_tf = []
    dummy_var_intent_tf = []

    # To store calls and called procedures names
    procedure_calls = []
    called_procedures = []

    # Search for calls to subroutines
    routine_calls = calls_to_routines(line)
    function_calls = calls_to_functions(line, vault, current_routine=current_block.routine)

    if check:
        null_return_val = [None, None, None, None, None]
    else:
        null_return_val = [None, None]

    if routine_calls:
        for routine_call in routine_calls:
            called_routine = find_called_routine(routine_call)
            if called_routine == "date_and_time":
                continue
            procedure_calls.append(routine_call)
            called_procedures.append(called_routine)
    elif function_calls:
        for function_call in function_calls:
            procedure_calls.append(function_call)
            called_procedures.append(find_called_function(function_call))
    # Search for pointer assignment and returns if found
    elif is_pointer_assignment(line):
        ptr, target = get_pointer_target(line, current_block.routine, vault, check)

        if [ptr, target] == [None, None] or ptr.type not in ["single", "double", "rpe_var"]:
            return null_return_val
        if ptr.type != target.type:
            message = "POINTER => " + ptr.name + " is " + ptr.type + " instead of  " + target.type + \
                      "in procedure" + current_block.routine.name + "in file: " + current_block.module_name + "f90"
            if check:
                print(message)
            else:
                raise PointerTarged(message)
        all_var.append(ptr)
        all_dummy_var.append(target)
    # Nothing found
    else:
        return null_return_val

    # If are there calls to procedures
    if called_procedures:
        for procedure_call, called_procedure in zip(procedure_calls, called_procedures):
            called_arguments = find_call_arguments(procedure_call)
            # TODO: NEMO specific workaround, need to be solved in a different way.
            if called_procedure in ["mpp_minloc", "mpp_maxloc"]:
                v, av = manage_loc_exception(called_arguments, vault, routine=current_block.routine)
                all_var += v
                all_dummy_var += av
                continue
            if not called_arguments:
                continue
            try:
                procedure = vault.get_procedure(called_procedure, module_name=current_block.module_name)
            except ProcedureNotFound:
                continue
            indices_to_ignore = []

            if isinstance(procedure, Interface):
                 procedure = find_proper_procedure_from_interface(procedure, current_block, vault, called_arguments, check,
                                                                 indices_to_ignore, called_procedure )
            if procedure is None:
                continue
            for index, argument in enumerate(called_arguments):
                if not check:
                    if index in indices_to_ignore:
                        continue
                key = None
                if is_keyword_argument(argument):
                    [key, argument] = argument.split("=", 1)
                    key = key.strip()
                    argument = argument.strip()
                    var_type = type_of_contents(argument, routine=current_block.routine, vault=vault)
                else:
                    var_type = type_of_contents(argument, routine=current_block.routine, vault=vault)

                if var_type not in ["single", "double", "rpe_var"]:
                    continue

                if key is not None:
                    dummy_var = procedure.get_variable_by_name(key)
                else:
                    dummy_var = procedure.get_variable_by_position(index)
                # In case of the argument being an input, avoid binding the variables.
                # The exception is when the dummy argument has the pointer attribute.
                if not check and dummy_var.intent == "in" and not dummy_var.is_pointer:
                    continue
                if not check:
                    try:
                        var = retrieve_variable(argument, routine=current_block.routine, vault=vault)
                        all_var.append(var)
                        all_dummy_var.append(dummy_var)
                    except AssertionError:
                        continue
                else:
                    if var_type != dummy_var.type:
                        var_name = clean_contents(argument)
                        print("ARGUMENT => ", var_name, " is ", var_type, " instead of  ", dummy_var.type,
                              "in call to", called_procedure, "file: ", current_block.routine.module.name, ".f90")
                        procedure_tf.append(called_procedure)
                        arguments_proc_tf.append(argument)
                        argument_index_tf.append(index)
                        dummy_var_type_tf.append(dummy_var.type)
                        dummy_var_intent_tf.append(dummy_var.intent)

    if check:
        return [procedure_tf, arguments_proc_tf, argument_index_tf, dummy_var_type_tf, dummy_var_intent_tf]
    else:
        return [all_var, all_dummy_var]


def track_dependencies_in_file(filename, vault, graph):
    try:
        current_block = Current_block(vault[filename.split("/")[-1].replace(".f90", "")].main())
    except AttributeError:
        warnings.warn("No module %s" % filename)
        return
    f = ReadSourceFile(filename)

    for line in f.lines:
        # Returns all REAL var on the line and corresponding dummy argument
        var, dummy_var = retrieve_real_in_line(line, vault, current_block=current_block)
        if [var, dummy_var] != [None, None]:
            for v, dv in zip(var, dummy_var):
                # Create nodes
                create_nodes([v, dv], graph)
                # Add edges
                create_edges(v, dv, graph)
        else:
            current_block = in_which_block(line, current_block, vault=vault)


def propagate_dependencies(vault, graph=None):
    variables_in_graph = [v for v in vault.variables if var_identifier(v) in graph.nodes]
    var_dict = {}
    for v in variables_in_graph:
        var_dict[var_identifier(v)] = v
    undirected_graph = graph.to_undirected()
    for v in variables_in_graph:
        cc = nx.node_connected_component(undirected_graph, var_identifier(v))
        try:
            v.same_as = [var_dict[n] for n in cc]
        except KeyError:
            raise KeyError


def var_identifier(var):
    return "%s#%s#%s#%s" % (var.name, var.routine.name, var.routine.module.name, str(var.id))


def find_alternative_procedures(interface, argument_types, argument_dimensions,
                                keyword_arguments, vault, check, indices_to_ignore):
    # Alternative procedures
    alternative_procedures = []
    for _in, _type in enumerate(argument_types):
        new_argument_types = argument_types[:]
        if _type == "single":
            new_argument_types[_in] = "double"
        elif _type == "double":
            new_argument_types[_in] = "single"
        else:
            continue
        try:
            pp = match_argument_info_and_interface(new_argument_types, interface,
                                                   argument_dimensions=argument_dimensions,
                                                   keyword_arguments=keyword_arguments, vault=vault)
            alternative_procedures.append(pp)
            if not check:
                indices_to_ignore.append(_in)
        except AssertionError:
            continue
    if check and alternative_procedures:
        return alternative_procedures
    return None


def find_proper_procedure_from_interface(interface, current_block, vault, called_arguments,
                                         check, indices_to_ignore, called_procedure):
    argument_types = [type_of_contents(argument, routine=current_block.routine, vault=vault) for argument in
                      called_arguments]
    argument_dimensions = [dimension_of_contents(argument, routine=current_block.routine, vault=vault) for argument
                           in called_arguments]
    keyword_arguments = [_x.split("=")[0].strip() if is_keyword_argument(_x) else False for _x in
                         called_arguments]
    # Checking if some of the arguments does not necessarily need to be bounded to the dummy
    # because there's already an existing version within the same interface with a different precision

    # In case only a procedure coincides with the dimensions, return it
    # dimensions_of_procedures = [[[v.dimension, v.position] for v in [_v for _v in p.variables if _v.is_dummy_argument]]
    #                             for p in interface.procedures]
    # dimensions_of_procedures.sort(key=lambda x: x[1] if len(x) >1 else x)
    # dimensions_of_procedures = [[dim[0] for dim in dof] for dof in dimensions_of_procedures]

    dimensions_of_procedures = [[v.dimension for v in [_v for _v in p.variables if _v.is_dummy_argument]]
                                for p in interface.procedures]
    have_the_same_dimensions = [dims == argument_dimensions for dims in dimensions_of_procedures]
    if sum(have_the_same_dimensions) == 1:
        for procedure, coincides in zip(interface.procedures, have_the_same_dimensions):
            if coincides:
                return procedure
    # Alternative procedures
    alternative_procedures = find_alternative_procedures(interface, argument_types, argument_dimensions,
                                                         keyword_arguments, vault, check, indices_to_ignore)


    # Classical match
    try:
        interface = match_argument_info_and_interface(argument_types, interface,
                                                      argument_dimensions=argument_dimensions,
                                                      keyword_arguments=keyword_arguments, vault=vault)
        return interface
    except AssertionError:
        if check and alternative_procedures:
            return alternative_procedures[0]
        if check and not alternative_procedures:
            # In case there wasn't a match with the interface, check if through a variable cast it can work
            # TODO: Workaround added to deal with the issue of lbc_lnk_multi in bdyice which has tons of parameters and brakes the combinatorial approach.
            if called_procedure == "lbc_lnk_multi":
                types_to_test = []
            else:
                types_to_test = create_type_combinations(argument_types)
            matches = []
            for t in types_to_test:
                try:
                    m = match_argument_info_and_interface(
                        t,
                        interface,
                        argument_dimensions=argument_dimensions,
                        keyword_arguments=keyword_arguments,
                        vault=vault,
                    )
                    matches.append(m)
                    # break
                except AssertionError:
                    continue
            if len(matches) == 1:
                return matches[0]
            elif len(matches) > 1:
                print("Multi-match!")
            else:
                print("No match!")
            if isinstance(interface, Interface):
                print("INTERFACE: ", current_block.routine.name, interface.name,
                      [at for at in argument_types], "file: ")
                return None
        else:
            # TODO: This workaround here was required because the function dimension_of_contents still
            # does not work properly.
            # TODO: Probably not needed anymore
            try:
                interface = match_argument_info_and_interface(argument_types, interface,
                                                              argument_dimensions=None,
                                                              keyword_arguments=keyword_arguments, vault=vault)
                return interface
            except AssertionError:
                raise AssertionError
