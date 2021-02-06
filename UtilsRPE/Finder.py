import AutoRPE.UtilsRPE.CurrentBlock as CurrentBlock
from AutoRPE.UtilsRPE.Cleaner import remove_comments
import AutoRPE.UtilsRPE.DerivedTypeDealer as DerivedTypeDealer
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.Error as Error
import warnings
import re


def find_function_type_from_header(header, var_declaration):
    # Get the function name
    fun_name = header.lower().split('function')[1]
    fun_name = fun_name.split("(")[0]
    fun_name = fun_name.replace("(", "")
    fun_name = fun_name.strip()

    # Check if a return val is declared
    if header.lower().count("result"):
        ret_val = header.lower().split('result')[1]
        ret_val = ret_val.replace('results', '')
        ret_val = ret_val.replace('(', '')
        ret_val = ret_val.replace(')', '').strip()
    else:
        ret_val = fun_name

    # Check if the return_val typ is specified among the function variables
    declaration_of_retval = [v.split("::")[1].lower().strip() for v in var_declaration
                             if v.split("::")[1].lower().strip() in [fun_name, ret_val]]
    if declaration_of_retval:
        return None, declaration_of_retval[0]
    # The type is specified in front of the function
    pattern = "(.*)function"
    match = re.search(pattern, header.strip(), re.IGNORECASE)
    fun_type = remove_brackets_content(match.groups(0)[0].strip().lower())
    if fun_type == "real":
        real_declaration = match.group(1)
        real_type_pattern = r"real\((.*)\)"
        nt = re.match(real_type_pattern, real_declaration, re.I)
        try:
            fun_type = VariablePrecision.lookup_table[nt.group(1)]
        except AttributeError:
            fun_type = VariablePrecision.wp

    if match.group(0).count('rpe_var'):
        return 'rpe_var', fun_name
    else:
        return fun_type, fun_name


def find_var_elsewhere(variable, file_objects):
    pattern = r"[^\w]%s[^\w]"

    files = [module.name for module in variable.procedure.module.used_by]
    files.append("%s.f90" % variable.procedure.module.name)
    files_to_search = []
    for f in file_objects:
        if f in files:
            files_to_search.append(file_objects[f])
        if len(files_to_search) == files:
            break

    return [f for f in files_to_search if re.search(pattern % variable.name, f.text)]


def find_module_and_line_of_allocation(variable):
    module = variable.module
    for line_index,  line in enumerate(module.lines):
        if re.search(r"allocate *\(.*[^a-zA-Z0-9_%]" + variable.name + "[^a-zA-Z0-9_%]", line, re.IGNORECASE):
            return module, line_index

    module_where_var_appears = variable.procedure.module.used_by
    for module in module_where_var_appears:
        for line_index, line in enumerate(module.lines):
            if re.search(r"allocate *\(.*[^a-zA-Z0-9_%]" + variable.name + "[^a-zA-Z0-9_%]", line, re.IGNORECASE):
                return module, line_index
    warnings.warn("Allocation of variable %s not found" % variable.name)
    return None, None


def find_declaration_line(variable, filepath, vault, additional_files=None):
    # Finds line at which the variable is declared
    # WARNING: if the line of the declaration is split, it merges the line in the file
    #          and therefore this function can modify the file
    import re
    # Declaration patterns

    # Standard pattern
    pattern = r"::.*\b%s\b" % variable.name

    # Exception pattern (line is split)
    exception_pattern = r"&.*\b%s\b" % variable.name
    # Common real variable declaration pattern
    real_pattern = r"real.*::"

    def load_lines(filepath):
        with open(filepath, "r") as f:
            # Sometimes people decide that is ok to copy and paste non UTF-8 character in comments. It isn't.
            try:
                lines = [l for l in f]
            except UnicodeDecodeError:
                raise UnicodeDecodeError("The file %s contains non UTF-8 character.\n "
                                         "Please clean, and retry.", filepath)
        return lines

    # Check if the file contains exceptions and fix them
    check_for_exceptions = True
    while check_for_exceptions:
        # Setting this to False, will only activate this again in case a case is found
        check_for_exceptions = False
        lines = load_lines(filepath=filepath)
        current_block = CurrentBlock.CurrentBlock(vault[variable.procedure.module.name].main)
        for index, line in enumerate(lines):
            line = remove_comments(line).strip()
            if current_block.procedure == variable.procedure:
                m = re.search(exception_pattern, line)
                if m:
                    declaration_displacement = 1
                    if remove_comments(lines[index - 1]).strip()[0] == "&":
                        while remove_comments(lines[index - declaration_displacement]).strip()[0] == "&":
                            declaration_displacement = declaration_displacement + 1
                    if re.search(real_pattern, lines[index - declaration_displacement], re.I):
                        merge_line_range(filepath, index - declaration_displacement)
                        check_for_exceptions = True
                        break
            current_block.in_which_block(line, vault=vault)

    # Lines should be already updated since in case being modified it checks for exceptions again.

    # Search for declarations
    declarations = []
    current_block = CurrentBlock.CurrentBlock(vault[variable.procedure.module.name].main)

    type_def = None
    for index, line in enumerate(lines):
        line = remove_comments(line).strip()
        type_def = DerivedTypeDealer.in_which_type_definition(line, type_def)
        if re.search(pattern, line):
            if current_block.procedure == variable.procedure:
                if variable.is_member_of is None:
                    declarations.append(index)
                elif variable.is_member_of == type_def:
                    declarations.append(index)
                else:
                    pass
        else:
            current_block.in_which_block(line, vault=vault)
    if declarations:
        return declarations

    include_declaration = [line for line in lines if line.count("#include")]
    # If no line has been found in this file searches for possible additional files
    if additional_files is not None:
        for declaration in include_declaration:
            h90_file = declaration.split("#include")[1]
            if h90_file.lower().count("h90"):
                h90_file = h90_file.strip().replace("\"", "")
                additional_files.append(h90_file)
    raise Error.LineNotFound


def find_file_and_line_of_namelist_reading(variable):
    pattern = r"namelist.*[^\w]%s[^\w]" % variable.name
    try:
        module = [m for m in [variable.module] + variable.procedure.module.used_by
                  if m.name == variable.appears_in_namelist][0]
    except IndexError:
        raise Error.ModuleNotFound("Unable to find module %s in used module of var %s"
                                   % (variable.appears_in_namelist % variable.name))
    namelist_name = None
    for line in module.lines:
        if re.search(pattern, line, re.IGNORECASE):
            pattern2 = r"namelist/(.*)/.*%s[^\w]" % variable.name
            match = re.search(pattern2, line, re.IGNORECASE)
            namelist_name = match.group(1)
            break
    if namelist_name:
        for index, line in enumerate(module.lines):
            pattern3 = r"read *\(.*[^\w]%s[^\w]" % namelist_name
            if re.search(pattern3, line, re.IGNORECASE):
                return module, index
    return None, None


def find_first_use(variable):
    procedure = variable.procedure
    module = procedure.module

    # pattern = '(^|\W+)%s(\W+|$)' % variable.name
    pattern = r'\W*%s\W*' % variable.name
    searching = False
    loop_level = 0
    loop_start = None
    in_where_statement = False
    where_statement_start = None

    # Scroll all the lines
    for line_index, line in enumerate(module.lines):
        line = line.strip().lower()
        # Until it finds the subroutine to which the variables belongs (routine.name)
        if not searching:
            match = re.search(r"(subroutine|function) *(\w*)", line, re.IGNORECASE)
            if match:
                called_subprogram = match.group(2)
                if called_subprogram.lower() == procedure.name.lower():
                    searching = True
        # In the subroutine
        else:
            # Scroll all the lines searching for the first use
            if re.search(pattern, line, re.IGNORECASE):
                # skip declarations: this is a really bad workaround, but avoids false positive that will block compilation.
                if line.count("::") or line.lower().count("implicit none"):
                    continue
                # Skip the first line
                elif line.count("subroutine"):
                    # Reach the end: the variable has not been used
                    if line.count("end subroutine"):
                        break
                    continue
                # Skip import statements
                elif line.find("use ") == 0:
                    continue
                # Other statement
                elif line.find("data ") == 0:
                    continue
                else:
                    # The variable is found
                    if in_where_statement:
                        # Inside a where statement
                        return module, where_statement_start
                    else:
                        # In a (nested) loop
                        if loop_level > 0:
                            return module, loop_start
                        # On a normal line
                        else:
                            return module, line_index
            elif line.count("end subroutine"):
                break
            # Whenever a 'do loop' starts increment nesting index
            elif re.search(r"^ *do *[\w]* *=", line, re.IGNORECASE):
                if loop_level == 0:
                    loop_start = line_index
                loop_level += 1
            # Whenever a 'do loop' ends decrement nesting index
            # This way match bot the expression 'end do' and 'enddo' but excludes matches like 'enddo loop_name'
            elif re.search(r"^ *end\s*do", line, re.IGNORECASE):
                loop_level -= 1
            # Do the same for where statement
            elif line.find("where") == 0:
                in_where_statement = True
                where_statement_start = line_index
            elif line.find("end where") == 0:
                in_where_statement = False
    return None, None


## PRIVATE
def find_line_in_sourcefile(variable):
    pattern = r"namelist.*[^\w]%s[^\w]" % variable.name
    namelist_name = None
    for module in [variable.module] + variable.procedure.module.used_by:
        for line in module.lines:
            if re.search(pattern, line, re.IGNORECASE):
                pattern2 = r"namelist/(.*)/.*%s[^\w]" % variable.name
                match = re.search(pattern2, line, re.IGNORECASE)
                namelist_name = match.group(1)
                break
        if namelist_name:
            for index, line in enumerate(module.lines):
                pattern3 = r"read *\(.*[^\w]%s[^\w]" % namelist_name
                if re.search(pattern3, line, re.IGNORECASE):
                    return module, index
    return None, None


def _find_allocation_inside_declaration_scope(variable, vault):
    procedure = variable.procedure
    f = vault[variable.module.name]
    lines = f.lines
    if procedure.name == "main":
        for index, line in enumerate(lines):
            if line.lower().count("contains"):
                break
            else:
                if re.search(RegexPattern.variable_allocation % variable.name, line, re.IGNORECASE):
                    if re.search("allocate.*[^a-zA-Z0-9_%]" + variable.name + "[^a-zA-Z0-9_%]", line, re.IGNORECASE):
                        return index
    else:
        subrutine_index = [[index, l] for index, l in enumerate(lines)
                           if re.search(r"subroutine\s*%w" % variable.procedure.name.lower(), l, re.IGNORECASE)]
        for index, line in enumerate(lines[subrutine_index:]):
            if line.lower().count("end subroutine"):
                break
            if re.search(RegexPattern.variable_allocation % variable.name, line, re.IGNORECASE):
                if re.search("allocate.*[^a-zA-Z0-9_%]" + variable.name + "[^a-zA-Z0-9_%]", line, re.IGNORECASE):
                    return index + subrutine_index
    return None

def remove_brackets_content(string):
    op = [i for i, x in enumerate(string) if x == "("]
    cp = [i for i, x in enumerate(string) if x == ")"]
    _new_line = []
    for n in range(len(string)):
        # If comma index n is outside parenthesis (number of openings equal number of closings) substitute
        if len([x for x in op if x <= n]) == len([x for x in cp if x < n]):
            _new_line += [string[n]]
    return "".join(_new_line)


# Merge calls split on multiple lines and remove comments
def merge_line_range(file, index, fix_in_file=True):
    with open(file, "r") as f:
        lines = [l for l in f]
        line = remove_comments(lines[index]).strip()
        n_merged_lines = 1
        if line.count("&"):
            while line and line.strip()[-1] == "&":
                line1 = line
                while remove_comments(lines[index + n_merged_lines]).strip() == "":
                    n_merged_lines = n_merged_lines + 1
                line2 = remove_comments(lines[index + n_merged_lines])
                line = line1.replace("&", "").rstrip() + line2
                n_merged_lines = n_merged_lines + 1
            line = line.replace("&", "")
            line = re.sub(", +", ", ", line)
            line = re.sub(":  +", ":  ", line)
            line = line + "\n"
            if not fix_in_file:
                return line
        lines[index] = line
        for j in range(1, n_merged_lines):
            lines[index + j] = ""
    with open(file, "w") as f:
        text = "".join(lines)
        f.write(text)
