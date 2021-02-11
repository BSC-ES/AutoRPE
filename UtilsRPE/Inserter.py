import AutoRPE.UtilsRPE.CurrentBlock as CurrentBlock
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.BasicStructures as BasicStructures
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
import AutoRPE.UtilsRPE.Finder as Finder
import AutoRPE.UtilsRPE.Splitter as Splitter
import AutoRPE.UtilsRPE.Getter as Getter
import AutoRPE.UtilsRPE.Counter as Counter
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import warnings
import re
import itertools
from os.path import join, isfile


def insert_function(module, new_function, line_index):
    # Transform an implicit function in a normal function
    function_declaration, function_definition = module.lines[line_index].split("=")

    # Now that we stored the function we can delete its usage
    module.lines[line_index] = ""

    # Now we proceed to remove the variables declaration and the function declaration
    n_var = len(new_function.variables) + 1
    for _index, _line in enumerate(reversed((module.lines[:line_index]))):
        if n_var == 0:
            break
        if _line.count("::"):
            declared_var = _line.split("::")[1].strip()
            for var in new_function.variables:
                if var.name == declared_var or new_function.name == declared_var:
                    module.lines[line_index - _index - 1] = ""
                    n_var -= 1
                    break
    # Now remove these lines
    module.lines = BasicFunctions.remove_empty_lines(module.lines)

    # Search for a line to insert the new function definition
    fun_end = BasicFunctions.find_next_end(module.lines, line_index, "end subroutine")
    sbr_ned = BasicFunctions.find_next_end(module.lines, line_index, "end function")
    insertion_line = min(fun_end, sbr_ned) + 1
    # Insert the function

    module.lines.insert(insertion_line, "END FUNCTION")
    function_definition = "x =" + function_definition
    module.lines.insert(insertion_line, function_definition)
    if new_function.type == "rpe_var":
        ret_val_declaration = "type(" + new_function.type + ") :: x"
    else:
        ret_val_declaration = new_function.type + " :: x"
    module.lines.insert(insertion_line, ret_val_declaration)
    for var in new_function.variables:
        if var.type == "rpe_var":
            var_declaration = "type(" + var.type + ") :: " + var.name
        else:
            var_declaration = var.type + " :: " + var.name
        module.lines.insert(insertion_line, var_declaration)

    function_declaration = "FUNCTION" + function_declaration + "result(x)"
    module.lines.insert(insertion_line, function_declaration)

    module.rebuild_text()


def insert_use_rpe_statement(vault):
    for module in vault.modules:
        # Adding module rp_emulator (in theory adding this to par_kind.f90 should be enough,
        # but theory fails and compiler complains so I'll add it everywhere
        module.lines.insert(1, "USE rp_emulator")
        module.rebuild_text()


def insert_read_precisions_module_to_file_and_save(path_to_output, vault):
    # Adding the use statement in all the files.
    line_to_add = "   USE read_precisions\n"
    for module in vault.modules:
        module.lines.insert(1, line_to_add)
        module.rebuild_text()
        module.save_modified_file(path_to_output)


def create_read_precisions_module(path_to_sources, vault=None, target_module=None):
    from os.path import dirname, abspath
    print("\n\nCreating module to read precision namelist...")

    # Create module
    rpe_vars = [var for var in vault.variables if var.type == "rpe_var"]
    assigned_rpe_vars = [var for var in rpe_vars if var.mutable]
    ids = [var.id for var in assigned_rpe_vars]
    # Path to template is hardcoded
    package_directory = dirname(abspath(__file__))
    filename = package_directory + "/../AdditionalFiles/read_precisions_template"

    with open(filename, "r") as input_file:
        template = input_file.read()
    module = template.replace("%NUMBER_OF_RPE_VARS%", "%i" % max(ids))
    with open(join(path_to_sources, "read_precisions.f90"), "w") as output_file:
        output_file.write(module)

    # Put call into target module
    if target_module:
        if isfile(join(path_to_sources, target_module)):
            with open(join(path_to_sources, target_module), "r") as input_file:
                original_source = input_file.read()

            lines = original_source.split("\n")
            lines.insert(1, "use read_precisions")
            for index, line in enumerate(lines):
                if line.lower().strip() == "private":
                    lines.pop(index)
            original_source = "\n".join(lines)

            with open(join(path_to_sources, target_module), "w") as output_file:
                output_file.write(original_source)
        else:
            warnings.warn("File %s not found in sources.\nUnable to insert read_precisions module")


def insert_variable_precision_after_subroutine_call(vault, counter):
    for module in vault.modules:
        try:
            current_block = CurrentBlock.CurrentBlock(module.main)
        except AttributeError:
            warnings.warn("No module %s" % module.name)
            return

        for _index, _line in enumerate(module.lines):
            # Find routine calls in line
            subroutine_calls = CallManager.call_to_subroutine(_line)
            variables_to_truncate = []
            if not subroutine_calls:
                # If not, look if the code is entering or exiting a routine block
                current_block.in_which_block(_line, vault)
            else:
                # Keep the condition if exists
                if _line.lower().strip().find("if(") == 0:
                    condition = BasicFunctions.close_brackets(_line)

                else:
                    condition = ""
                # If there's some call look at each one of them
                for call in subroutine_calls:
                    is_external = False
                    called_subroutine = CallManager.find_called_subroutine(call)
                    # If the routine is apply_truncation, continue
                    if called_subroutine == "apply_truncation":
                        continue
                    called_arguments = CallManager.find_call_arguments(call)
                    if not called_arguments:
                        # If there's no argument, continue
                        continue

                    # Check that we properly found the routine in the database
                    try:
                        # Find the procedure called (object)
                        procedure = vault.get_procedure_by_name(called_subroutine, current_block.module_name)
                        if isinstance(procedure, BasicStructures.SubRoutine):
                            pass
                        elif isinstance(procedure, BasicStructures.Interface):
                            procedure = Getter.get_interface_from_arguments(called_arguments, interface=procedure,
                                                                            procedure=current_block.procedure,
                                                                            vault=vault)
                    except Error.ProcedureNotFound:
                        warnings.warn("Subroutine not found in vault database %s" % called_subroutine)
                        is_external = True

                    # If the routine is in the database
                    if not is_external:
                        # Check each argument
                        for argument_index, argument in enumerate(called_arguments):
                            if argument.count("tmp_var_"):
                                # Skipping temporal variables
                                continue
                            # Look if argument is keyword argument
                            if Getter.is_keyword_argument(argument):
                                # In case it is a keyword argument, get the dummy argument using the name.
                                keyword = argument.split("=")[0].strip()
                                dummy_argument = procedure.get_variable_by_name(keyword)
                                if not dummy_argument:
                                    raise AssertionError("Keyword variable not found: %s" % keyword)

                                if dummy_argument.type != "rpe_var":
                                    # If the argument is not an rpe_var because it's passing the %val element
                                    # of the struct it should be truncated anyway.
                                    if dummy_argument.type in VariablePrecision.real_types and argument.count("%val"):
                                        variables_to_truncate.append(argument.replace("%val", "").strip())
                                elif dummy_argument.intent == "out" or dummy_argument.intent == "inout":
                                    variables_to_truncate.append(argument)
                            else:
                                dummy_argument = procedure.get_variable_by_position(argument_index)
                                if not dummy_argument:
                                    raise AssertionError("Variable not found in position: %i" % argument_index)
                                if dummy_argument.type != "rpe_var":
                                    if dummy_argument.type == VariablePrecision.real_types and argument.count("%val"):
                                        # If the argument contains whichever operations, for sure is intent in
                                        is_c2f = CallManager.is_call_to_function(argument, current_block.procedure,
                                                                                 vault)
                                        has_op = NatureDeterminer.has_operations(argument)
                                        if not is_c2f and not has_op:
                                            argument = argument.split("%val", 1)[0]
                                            if argument:
                                                variables_to_truncate.append(argument.strip())
                                            else:
                                                raise AssertionError
                                elif dummy_argument.intent == "out" or dummy_argument.intent == "inout":
                                    variables_to_truncate.append(argument)
                    else:
                        # If the routine is external
                        for argument_index, argument in enumerate(called_arguments):
                            argument_type = Getter.get_type_of_contents(argument, procedure=current_block.procedure,
                                                                        vault=vault)
                            if argument_type == "rpe_var":
                                variables_to_truncate.append(argument)
                            elif argument_type in VariablePrecision.real_types and argument.count("%val"):
                                if NatureDeterminer.has_operations(argument):
                                    for var in Splitter.split_elements_in_operations(argument):
                                        variables_to_truncate.append(var.replace("%val", "").strip())
                                else:
                                    variables_to_truncate.append(argument.replace("%val", "").strip())
            i = _index
            for variable in variables_to_truncate:
                i = insert_in_line(variable, module, current_block.procedure, counter, i, vault=vault,
                                   condition=condition)

        module.rebuild_text()


def insert_variable_precision_specification(variable, module, insertion_line, condition=""):
    # Add precision specification
    new_line = condition + "    %s%%sbits = emulator_variable_precisions(%i)" % (variable.name, variable.id)
    module.lines.insert(insertion_line, new_line)

    # Add variable usage specification
    new_line = condition + "    variable_is_used(%i) = .true." % variable.id
    module.lines.insert(insertion_line, new_line)

    module.rebuild_text()


def insert_variable_usage(variable, module, insertion_line, condition=None):
    if condition is None:
        condition = ""

    # Add variable usage specification
    new_line = condition + "    variable_is_used(%i) = .true." % variable.id
    module.lines.insert(insertion_line, new_line)

    module.rebuild_text()


def insert_variable_truncation(variable, sourcefile, insertion_line, condition=None):
    if condition is None:
        condition = ""
    new_line = condition + "    CALL apply_truncation(%s)" % variable.name
    sourcefile.lines.insert(insertion_line, new_line)
    sourcefile.rebuild_text()


def insert_variable_precision_specification_to_allocatable(variable, counter_object):
    module, allocation_line = Finder.find_module_and_line_of_allocation(variable)
    if module:
        variable.id = counter_object.count
        variable.mutable = True
        counter_object.up()
        insert_variable_precision_specification(variable, module, allocation_line + 1)
        insert_variable_usage(variable, module, allocation_line + 1)


def insert_variable_precision_specification_to_namelist_parameter(variable, counter_object):
    module, reading_line = Finder.find_file_and_line_of_namelist_reading(variable)
    if module:
        variable.id = counter_object.count
        variable.mutable = True
        counter_object.up()
        insert_variable_precision_specification(variable, module, reading_line + 1)
        insert_variable_usage(variable, module, reading_line + 1)
    else:
        warnings.warn("Variable %s not found" % variable.name)


def insert_variable_precision_to_routine_variable(variable, counter_object):
    module, first_use_line = Finder.find_first_use(variable)
    if module:
        variable.id = counter_object.count
        variable.mutable = True
        counter_object.up()
        _line = module.lines[first_use_line]
        if re.search(r'^\s*if\s*\(', _line, re.I):
            condition = BasicFunctions.close_brackets(_line)
        else:
            condition = ""
        insert_variable_precision_specification(variable, module, first_use_line, condition)
        insert_variable_truncation(variable, module, first_use_line + 1, condition)
        insert_variable_usage(variable, module, first_use_line + 2, condition)
    else:
        warnings.warn("Variable %s not found %s in routine %s" % (
            variable.name, variable.procedure.module.name, variable.procedure.name))


def insert_in_line(var, source_file, procedure, counter, line_index, vault=None, condition=None):
    inner_index = line_index
    var_object = Getter.get_variable(var, procedure, vault)
    # Need to solve parameter issue here
    if var_object.is_parameter:
        return inner_index
    elif var_object.intent == "in":
        return inner_index

    sbits_assignation = "    %s%%sbits = emulator_variable_precisions(%i)"
    apply_truncation = "    CALL apply_truncation(%s) "

    if var_object.id is None:
        var_object.id = counter.count
        var_object.mutable = True
        counter.up()
    if var.count('='):
        var = var.split('=')[1].strip()

    source_file.lines.insert(inner_index + 1, condition + sbits_assignation % (var, var_object.id))
    source_file.lines.insert(inner_index + 2, condition + apply_truncation % var)

    return inner_index + 2


def add_sbits_to_rpe_variables(vault):
    print("\n\nAssigning significant bits...")

    def condition(v):
        return v.type == "rpe_var" and not v.is_parameter and not v.name.count("tmp_var_")

    rpe_variables = [var for var in vault.variables if condition(var) and var.dimension is not None]
    allocatable, non_allocatable = Splitter.split_vars_by_allocatable(rpe_variables)
    var_counter = Counter.Counter()
    # Allocatable
    for variable in allocatable:
        insert_variable_precision_specification_to_allocatable(variable, var_counter)

    # Non allocatable that appear in a namelist
    na_in_namelist, na_not_in_namelist = Splitter.split_by_appearance_in_namelist(non_allocatable)
    for variable in na_in_namelist:
        insert_variable_precision_specification_to_namelist_parameter(variable, var_counter)
    in_main, not_in_main = Splitter.split_vars_by_main_or_not(na_not_in_namelist)

    # Variables inside routines
    for variable in not_in_main:
        if not isinstance(variable.procedure, BasicStructures.DerivedType) and variable.intent != "in":
            insert_variable_precision_to_routine_variable(variable, var_counter)

    # Adding sbits assignation and apply_truncation after routine calls
    insert_variable_precision_after_subroutine_call(vault, var_counter)


def add_function_to_argument(string, field_index, _function, number_of_fields=None):
    # Given a line with a call, add a call to a function in a specific field by index.
    num_arguments, interval = CallManager.find_argument_intervals(string, field_index)
    if num_arguments <= field_index:
        return string
    if number_of_fields:
        if number_of_fields is not num_arguments:
            return string
    first_segment = string[:interval[0]]
    intermediate_segment = string[interval[0]:interval[1]]
    last_segment = string[interval[1]:]

    # The arguments containing a literal are discarded (Probably a bad workaround)
    if intermediate_segment.count("'"):
        #     return _line
        # raise ValueError("Probably the argument should not contain quotes at this point")
        warnings.warn("Probably the argument should not contain quotes at this point:\n%s" % intermediate_segment)

    # The arguments that already contain a call to the function are discarded (Probably a bad workaround)
    if re.match(r"^ *%s *\(.*" % _function, intermediate_segment):
        # raise ValueError("Probably the argument should not contain %s at this point" % _function)
        return string

    # If there are named arguments, add the function to the actual argument
    # (if the equal sign is inside a parenthesis, this should not be done)
    named_argument_workaround = False

    if intermediate_segment.count("="):
        if intermediate_segment.count("("):
            if intermediate_segment.find("=") < intermediate_segment.find("("):
                named_argument_workaround = True
        else:
            named_argument_workaround = True

    if named_argument_workaround:
        parts = intermediate_segment.split("=")
        intermediate_segment = "%s=%s( %s )" % (parts[0], _function, parts[1])
    else:
        intermediate_segment = "%s( %s )" % (_function, intermediate_segment)
    string = "%s%s%s" % (first_segment, intermediate_segment, last_segment)
    return string


def add_val_to_argument2(argument, string):
    if NatureDeterminer.has_operations(argument):
        operands = Splitter.split_elements_in_operations(argument)
        for op in operands:
            string = replace_variable_exact_match(op, op + "%val", string)
    else:
        string = replace_variable_exact_match(argument, argument + "%val", string)
    return string


def add_val_to_argument(string, _field):
    for i in [_field]:
        num_arguments, intervals = CallManager.find_argument_intervals(string)
        interval = intervals[i]
        start = interval[0]
        end = interval[1]
        if string[start] == "/":
            start += 1
        if string[end - 1] == "/":
            end -= 1
        first_segment = string[:start]
        intermediate_segment = string[start:end]
        last_segment = string[end:]
        if intermediate_segment.strip()[:2] == "(/":
            intermediate_segment = intermediate_segment.strip()[2:]
            first_segment = first_segment + "(/"
        if intermediate_segment.strip()[-2:] == "/)":
            intermediate_segment = intermediate_segment.strip()[:-2]
            last_segment = "/)" + last_segment

        string = "%s %s%%val %s" % (first_segment, intermediate_segment, last_segment)
    return string


def add_rpe_to_argument(string, field_index, number_of_fields=None):
    string = add_function_to_argument(string, field_index, "rpe", number_of_fields)
    return string


def add_rpe_var_to_arguments(string):
    num_arguments, intervals = CallManager.find_argument_intervals(string)
    for i in range(num_arguments):
        num_arguments, intervals = CallManager.find_argument_intervals(string)
        interval = intervals[i]
        start = interval[0]
        end = interval[1]
        if string[start] == "/":
            start += 1
        if string[end - 1] == "/":
            end -= 1
        first_segment = string[:start]
        intermediate_segment = string[start:end]
        last_segment = string[end:]
        string = "%s rpe_var( 52, %s ) %s" % (first_segment, intermediate_segment, last_segment)
    return string


def add_real_to_argument(string, field_index, number_of_fields=None):
    string = add_function_to_argument(string, field_index, "real", number_of_fields)
    return string


def replace_variable_exact_match(piece_to_replace, replacement, str):
    # In case our string does not start with a - or +, we'll add the \b to indicate a word border
    if piece_to_replace.strip()[0] not in ["-", "+"]:
        piece_to_replace = "\\b" + piece_to_replace.strip()
    # Adapt the string to fulfill regex rules
    piece_to_replace = piece_to_replace.replace("+", r"\+")
    piece_to_replace = piece_to_replace.replace("-", r"\-")
    piece_to_replace = piece_to_replace.replace("*", r"\*")
    if piece_to_replace.count("("):
        piece_to_replace = piece_to_replace.replace("(", "\s*\(")
        # Avoid matching structures
        if not piece_to_replace.count("%"):
            piece_to_replace = piece_to_replace.replace(")", "\)(?!%)")
        else:
            piece_to_replace = piece_to_replace.replace(")", "\)")
    else:
        piece_to_replace = piece_to_replace + "\\b(?!%val)"
        piece_to_replace = piece_to_replace + "\\b(?! *\()"
        # Before performing the substitution remove strings to avoid substitution inside them
    mask = BasicFunctions.literal_mask(str)
    literal_part = []
    n_of_literal = -1

    # Transforms the string in a list of char (strings are immutable and cannot be modified)
    str = list(itertools.chain.from_iterable([list(piece) for piece in list(str)]))
    for index, i in enumerate(mask):
        if i:
            # A new literal is beginning, add a list to store its value
            if index == 0 or not mask[index - 1]:
                n_of_literal += 1
                literal_part.append([])
            # The char is stored for late substitution
            literal_part[n_of_literal].append(str[index])
            # The char is overwrite with a placeholder
            str[index] = "#"

    # Reconvert the list to string and substitute the fix
    str = "".join(str)
    str = re.sub(piece_to_replace, replacement, str)

    # Substitutes one at a time the placeholder for the char
    for index, substitution in enumerate(literal_part):
        str = re.sub("#+", "".join(literal_part[index]), str, 1)

    return str


def remove_keywords(arguments):
    """
        In case there's a keyword argument, return only the value.
        """
    patt = "[a-zA-Z_0-9]* *=(.*)"
    for index, argument in enumerate(arguments):
        m = re.match(patt, argument.strip())
        if m:
            arguments[index] = m.group(1).strip()
    return arguments


def find_call_in_original_file(subprogram, argument, argument_index, _file, target_type="dp", fix=False):
    """
        Open a file and look for a specific line that contains the subprogram and the arguments.
    """
    # TODO: Probably shouldn't use sp and wp since those are model specific.
    if target_type == "sp":
        target_type = "wp"
    # Add a cast to the proper type
    new_argument = "REAL(%s, %s)" % (argument, target_type)
    # Fix in case the argument already had a cast, in which case we'll only change the type of the cast
    if new_argument.count("REAL(REAL("):
        patt = "REAL\((.*),(.*)\)"
        m = re.search(patt, argument)
        new_argument = "REAL(%s, %s)" % (m.group(1), target_type)
    # Fix the pattern to account for regex rules
    pattern = r"\b%s\b####$$$$%s" % (subprogram, argument)
    pattern = pattern.replace("(", "\(")
    pattern = pattern.replace(")", "\)")
    pattern = pattern.replace("+", "\+")
    pattern = pattern.replace("*", "\*")
    pattern = pattern.replace("####", ".*")
    pattern = pattern.replace("$$$$", r"(\b|, *)")
    pattern += r"(\b|[, )])"

    # Initialize found to False
    found = False

    # Open file
    with open(_file, "r") as f:
        lines = [l for l in f]
        for line_index, line in enumerate(lines):
            if line.lower().count("subroutine") or line.lower().count("function"):
                continue

            # In case there's a call to the target routine with a line continuation, fix it and call again the function
            if line.lower().count(subprogram):
                # The line contains the subprogram name but the pattern doesn't match
                line = BasicFunctions.remove_comments(lines[line_index]).strip()
                # Check if it is a call with split args
                if line and line.strip()[-1] == "&":
                    line = Finder.merge_line_range(_file, line_index, fix_in_file=False)
                    m = re.search(pattern, line, re.I)
                    if m:
                        # It merge the split call in one single line
                        Finder.merge_line_range(_file, line_index, fix_in_file=True)
                        # Now the function can properly fix the call
                        return find_call_in_original_file(subprogram, argument, argument_index, _file, target_type, fix)
            else:
                continue

            # Look for the call to the routine with the proper arguments
            m = re.search(pattern, line, re.I)
            if m:
                calls = CallManager.call_to_subroutine(line)

                if len(calls) > 1:
                    print("Now what?")
                arguments = remove_keywords(CallManager.find_call_arguments(calls[0]))
                # Check if the argument is placed in the proper place
                try:
                    if arguments.index(argument) != argument_index:
                        continue
                except ValueError:
                    # It seems that this can happen if the exact same combination
                    # of routine argument has been fixed before.
                    continue
                found = True
                # TODO: Need to account for the possibility of having the same argument in different positions.
                new_line = replace_variable_exact_match(argument, new_argument, line)
                lines[line_index] = new_line + "\n"

    # In case we found the call overwrite the file with the fix
    # Otherwise return False
    if found:
        if fix:
            code = "".join(lines).strip()
            with open(_file, "w") as output:
                output.write(code)
        return True
    else:
        return False


# This function will find the file where a variable is declared and will replace the declaration
# with a new one using the new precision spec.
def replace_declaration(variable, file_paths, vault, target_precision="dp"):
    files = file_paths
    module = variable.procedure.module.name
    module_file_paths = SourceManager.match_module_and_filename(module, files)
    replacement_done = False
    for filepath in module_file_paths:
        try:
            additional_files = []
            declaration_line_indexes = Finder.find_declaration_line(variable, filepath, vault, additional_files)
        except Error.LineNotFound:
            if len(additional_files):
                for h90_file in additional_files:
                    h90_file_path = [file for file in file_paths if file.count(h90_file)]
                    module_file_paths.extend(h90_file_path)
            else:
                pass
            continue
        replacement_done = True
        with open(filepath, "r") as f:
            try:
                data = [l for l in f]
            except UnicodeDecodeError:
                raise UnicodeDecodeError("The file %s contains non UTF-8 character.\n "
                                         "Please clean, and retry.", filepath)
            for declaration_line_index in declaration_line_indexes:
                declaration_line = data[declaration_line_index]
                new_line = replace_real_declaration(variable, declaration_line, target_precision=target_precision,
                                                    filename=filepath)
                data[declaration_line_index] = new_line
            updated_text = "".join(data)
        with open(filepath, "w") as output:
            output.write(updated_text)
    if not replacement_done:
        print("Declaration of variable %s with id %i not found in module %s" % (
            variable.name, variable.id, variable.procedure.module.name))


def change_code(list_filename, source_path, vault_path, target_precision="dp"):
    # The purpose of this function is to modify the declarations of several variables in a source-code.
    # As inputs it takes the path to the file with the list of variables, the path to the sources that will be modified
    # and the path to the vault database containing information about the code.
    #
    # This function takes the following inputs:
    # - list_filename: Path to a file that contains a list of variables that will be modified in the code
    # - source_path: Path to a folder that contains the source files of the code corresponding to the vault.
    # - vault_path: Path to a vault database.

    vault = SourceManager.load_vault(vault_path)
    variable_ids = SourceManager.load_variable_list(list_filename)
    file_paths = SourceManager.expand_sources(source_path=source_path)

    variables = [vault.get_variable_by_id(_id) for _id in variable_ids]
    for variable in variables:
        replace_declaration(variable, file_paths, vault, target_precision=target_precision)


## PRIVATE

# This function takes a declaration line (string) and updates it with the new type
# If the declaration contains more variables it keeps the other variables with the original attributes.
def replace_real_declaration(variable, declaration_line, target_precision="dp", filename=None):
    declaration_line_without_comments = BasicFunctions.remove_comments(declaration_line).strip()

    attributes, arguments = declaration_line_without_comments.split("::")
    variable_name = Getter.get_variable_name(arguments)

    # Real statement pattern
    pattern = "real *\(([^\)]*)\)"

    if len(variable_name) == 1:
        if declaration_line_without_comments[-1] == "&":
            new_declaration_line = "! WARNING!! the declaration hasn't been properly fixed!\n" + \
                                   declaration_line
            print("WARNING!! the declaration of %s in %s hasn't been properly fixed!" % (variable.name, filename))
        else:
            m = re.search(pattern, declaration_line_without_comments, re.I)
            if m:
                real_statement = m.group(0)
                precision_specification = m.group(1)
                new_real_statement = real_statement.replace(precision_specification, target_precision)
                new_declaration_line_without_comments = \
                    declaration_line_without_comments.replace(real_statement, new_real_statement)
                new_declaration_line = \
                    declaration_line.replace(declaration_line_without_comments, new_declaration_line_without_comments)
            else:
                warnings.warn("Problems finding real statement:\n%s" % declaration_line)
                new_declaration_line = "! WARNING!! the declaration hasn't been properly fixed!\n" + \
                                       declaration_line
        return new_declaration_line
    else:
        if variable.name not in variable_name:
            raise AssertionError("Variable %s not found in list of arguments" % variable.name, attributes)
        m = re.search(pattern, attributes, re.I)
        if m:
            real_statement = m.group(0)
            precision_specification = m.group(1)
            new_real_statement = real_statement.replace(precision_specification, target_precision)
            new_attributes = attributes.replace(real_statement, new_real_statement)
            additional_declaration = "%s :: %s" % (new_attributes, variable.name)
            m = re.search(r"(.*\b)%s(\b.*)" % variable.name, declaration_line_without_comments)
            if m:

                declaration_line_without_selected_var = "".join(m.groups(0))
            else:
                warnings.warn("WTF?")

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
