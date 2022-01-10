import AutoRPE.UtilsRPE.PostProc.OriginalFilesManager as OriginalFilesManager
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.BasicStructures as BasicStructures
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.AttributeParser as AttributeParser
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
import AutoRPE.UtilsRPE.Error as Error
import re


def load_used_variables(filename):
    f = open(filename, 'r')
    lines = f.readlines()
    used_variables = [l for l in lines]
    return [int(u.split()[0]) for u in used_variables]


def load_variable_list(filename, vault, is_used=False):
    """Recreate the list of banned variables from the info in comments of banned variable list, because
    if the AutoRPE version changed during the workflow the ids would no longer correspond to the right variables!"""
    from numpy import genfromtxt
    file_of_banned_var = genfromtxt(filename, skip_header=2, dtype='str', comments="!!")

    # Firs column will be ids of variables, second a separator
    id_of_banned_var = [line[0] for line in file_of_banned_var]
    # Third column: variable name
    var_name = [line[2] for line in file_of_banned_var]
    # Fourth column the variable subprogram
    var_procedure = [line[3] for line in file_of_banned_var]
    # Fifth column: variable module
    var_module = [line[4] for line in file_of_banned_var]
    # On the last column there can be if the variables was used or not
    if is_used:
        usage = [line[5] for line in file_of_banned_var]

    list_of_variables = []
    for v_name, v_procedure, v_module in zip(var_name, var_procedure, var_module):
        variable = vault.get_variable_by_hash(v_name, v_procedure, v_module)
        list_of_variables.append(variable)

    if is_used:
        # Separate the list between used or not
        return [[v for index, v in enumerate(list_of_variables) if usage[index] == 'T'],
                [v for index, v in enumerate(list_of_variables) if usage[index] == 'F']]
    else:
        # Simply return the list
        return list_of_variables


def get_var_to_convert(banned_variables, analysis_variables, vault):

    # Load list of variable ids
    banned_variables = load_variable_list(banned_variables, vault)
    # Add unused variables
    used_variables, unused_variables = load_variable_list(analysis_variables, vault, is_used=True)

    # f2read = open(used_variables, 'r')
    # f2write = open('analysis_var', 'w')
    # analysis_var = f2read.readlines()
    # analysis_var = [l.split() for l in analysis_var]
    # for var_id, is_used in analysis_var:
    #     var = vault.get_variable_by_id(int(var_id))
    #     f2write.write(str(var.id) + " # " + var.name + " " + var.procedure.name + " " + var.module.name + " " + is_used
    #                   + "\n")
    # f2write.close()
    banned_variables += unused_variables

    # List variables used in external calls, exclude dp and sp since they were already ok
    used_var_in_ext = [v for v in vault.variables if v.is_used_in_external and v.type == 'wp']
    banned_variables += used_var_in_ext

    # Real that did not enter the analysis: exclude sp, otherwise we will overwrite specific sp interface
    unanalyzed_real = [v for v in vault.variables if v.type == 'wp' and v not in used_variables + unused_variables and
                       not v.intent == 'in']
    banned_variables += unanalyzed_real

    # Propagate dependencies of the variables using same_as property
    for var in banned_variables:
        for additional_var in var.same_as:
            # This loop could be simplified, but would cause a mem error
            if additional_var not in banned_variables:
                banned_variables.append(additional_var)

    # Keep unique values
    return list(set([b for b in banned_variables if b.type == 'wp']))


def update_variables_precision(original_modules, var_to_be_changed):
    """
    The purpose of this function is to modify the declarations of several variables in a source-code.

    - source_path: Path to a folder that contains the source files
    - var_to_be_changed: list of variables that will be modified in the code
    """

    # For every variable in the banned, searches declaration through source files and change declaration's precision
    for index, variable in enumerate(var_to_be_changed):
        update_precision_declaration(variable, original_modules, variable.type)
        print("Updated precision of var ", variable.name, index)


def update_precision_declaration(variable, modules, target_precision="dp"):
    """
    Find the file where a variable is declared and replace the declaration precision specification with target_precision
    """
    var_module = variable.procedure.module.name
    # Skip variables in module example, that since is not really compiled contains errors
    if var_module == 'module_example':
        return
    # This is the module where the variables appear declared once the code is preprocessed
    original_module = [m for m in modules if m.module_name == var_module]

    if len(original_module) > 1 or not len(original_module):
        raise Error.ExceptionNotManaged

    original_module = original_module[0]
    # included_files = OriginalFilesManager.find_included_files(original_module, modules)

    # Find the variable original module and line declaration, merge the line if is split
    try:
        original_module, index_to_modify = find_and_merge_variable_declaration_line(variable, original_module)
    except Error.ProcedureNotFound:
        return

    line_to_modify = original_module.lines[index_to_modify]

    # Check that precision declaration has a different precision wrt target_precision
    original_precision = re.search(RegexPattern.precision_of_real_declaration, line_to_modify, re.I)

    if original_precision:
        original_precision = original_precision.group(3)
    else:
        # Check the precision if precision is specified on numbers
        real_with_precision = re.search(RegexPattern.real_number_with_precision, line_to_modify, re.I)
        if real_with_precision:
            line_to_modify = line_to_modify.replace(real_with_precision.group(1), "")
        else:
            raise Error.ExceptionNotManaged("Precision was not found for this declaration")
        # Remove leading underscore
        original_precision = real_with_precision.group(2)
        # Add precision to the real declaration
        line_to_modify = re.sub(RegexPattern.name_occurrence % "REAL", "REAL(" + original_precision + ")",
                                line_to_modify)
    # Check the precision is correct
    try:
        VariablePrecision.lookup_table[original_precision]
    except KeyError:
        raise Error.ExceptionNotManaged("Something went wrong, %s is not a real precision" % original_precision)

    # Avoid replacing variables whose precision was already of the correct type
    # TODO: these variables should not enter the analysis from the beginning
    if original_precision == target_precision:
        return

    original_module.lines[index_to_modify] = replace_real_precision(variable, line_to_modify,
                                                                    target_precision=target_precision)
    original_module.update_module_lines()


def replace_real_precision(variable, declaration_line, target_precision="dp"):
    """This function takes a declaration line (string) and updates it with the new type
    If the declaration contains more variables it keeps the other variables with the original attributes."""

    declaration_line_without_comments = BasicFunctions.remove_comments(declaration_line).strip()

    if variable.is_retval and NatureDeterminer.is_function_declaration_statement(declaration_line_without_comments):
        # A function return value was specified in front of the function name: variable name is function name
        variable_name = [variable.name]
    else:
        # Check how many variables are declared on this line
        attributes, arguments = declaration_line_without_comments.split("::")
        variable_name = AttributeParser.get_variable_name(arguments)

    # Parameter are treated like a single declaration line since they are always double
    if len(variable_name) == 1 or variable.is_parameter:
        # Matches with the entire real declaration, group 3 specifies the precision
        m = re.search(RegexPattern.precision_of_real_declaration, declaration_line_without_comments, re.I)
        if m:
            real_statement = m.group()
            precision_specification = m.group(3)
            new_real_statement = real_statement.replace(precision_specification, target_precision)
            new_declaration_line_without_comments = \
                declaration_line_without_comments.replace(real_statement, new_real_statement)
            new_declaration_line = \
                declaration_line.replace(declaration_line_without_comments, new_declaration_line_without_comments)
            return new_declaration_line
        else:
            raise Error.ExceptionNotManaged("Problems finding real statement:\n%s" % declaration_line)
    else:
        m = re.search(RegexPattern.precision_of_real_declaration, attributes, re.I)
        if m:
            real_statement = m.group(0)
            precision_specification = m.group(3)
            new_real_statement = real_statement.replace(precision_specification, target_precision)
            new_attributes = attributes.replace(real_statement, new_real_statement)
            additional_declaration = "%s :: %s" % (new_attributes, variable.name)
            m = re.search(r"(.*\b)%s(\b.*)" % variable.name, declaration_line_without_comments)
            if m:

                declaration_line_without_selected_var = "".join(m.groups())
            else:
                raise Error.ExceptionNotManaged("WTF?")

            # Comma patterns to remove the extra comma
            beginning_pat = "::( *\,)"
            beginning_pat_substitution = "::"
            middle_pat = ",( *,)"
            middle_pat_sub = ","
            last_pat = "(, *)$"
            last_pat_sub = ""

            for pat, sub in [(beginning_pat, beginning_pat_substitution), (middle_pat, middle_pat_sub),
                             (last_pat, last_pat_sub)]:
                m = re.search(pat, declaration_line_without_selected_var)
                if m:
                    new_declaration_line_without_comments = re.sub(pat, sub, declaration_line_without_selected_var)
                    new_declaration_line = declaration_line.replace(declaration_line_without_comments,
                                                                    new_declaration_line_without_comments)
                    break
        else:
            pass

        # Adding proper indentation
        leading_spaces = (len(new_declaration_line) - len(new_declaration_line.lstrip()))
        new_declaration_line = "%s%s\n%s" % (
            leading_spaces * " ", additional_declaration.lstrip(), new_declaration_line)

        return new_declaration_line


def find_and_merge_variable_declaration_line(variable, module):
    """
    Given a variable and a module:
              1) Search for the variable.subprogram declaration
              2) Among the declarations search the variable.name
              3) If the variable declaration is split, merge the line and update both the module and the index
    Returns the index
    """

    # The var is a global variable, declared at the beginning of a module
    if variable.procedure.name == "main":
        start, end = OriginalFilesManager.find_main_declarations_index(module)
    # The variable is member of a structure
    elif isinstance(variable.procedure, BasicStructures.DerivedType):
        start, end = OriginalFilesManager.find_structure_declarations_index(variable.procedure, module)
    # The variable is a private var of a subprogram
    else:
        module, [start, end] = OriginalFilesManager.find_subprogram_declarations_index(variable.procedure, module)

    declaration_index = None
    for index, line in enumerate(module.lines[start:end + 1]):
        # Skip lines that contains just comments
        line = BasicFunctions.remove_comments(line)
        if not line.strip():
            continue
        # The firs match will be declaration, since we are checking only declaration lines
        if re.search(RegexPattern.escape_string(variable.name), line):
            # Check declaration is on the same line of precision specification
            declaration_index = start + index
            if not line.count('::') or line.count("&"):
                # It rebuilds split line inside the module object and return merged line, and updated index
                declaration_index = OriginalFilesManager.rebuild_split_line(declaration_index, module)
            break

    if declaration_index is None:
        if variable.is_retval:
            return OriginalFilesManager.find_function_type_specification(variable.procedure, module)
        else:
            # The var can be declared in some .h90 included file
            for header in module.header_files:
                try:
                    return find_and_merge_variable_declaration_line(variable, header)
                except (Error.LineNotFound, Error.ProcedureNotFound) as e:
                    continue
        raise Error.LineNotFound("Line not found")

    # Return original module object  and index of the declaration
    return module, declaration_index


def remove_CAST(original_modules):
    for module in original_modules:
        for line_idx, line in enumerate(module.lines):
            if module.module_name == 'single_precision_substitute':
                continue
            cast = [c.start() for c in re.finditer(RegexPattern.CAST, line)]
            for i_cast in cast[::-1]:
                cast_call = BasicFunctions.close_brackets(line[i_cast:])
                cast_argument = CallManager.find_call_arguments(cast_call)
                if len(cast_argument) != 1:
                    raise Error.ExceptionNotManaged("CAST should have just one argument, check")
                cast_argument = cast_argument[0]
                module.lines[line_idx] = module.lines[line_idx].replace(cast_call, cast_argument)
