from __future__ import print_function
from os.path import dirname, abspath, isfile


# Get all files contained in a source path (recursive)
def expand_sources(source_path):
    from os import walk
    from os.path import join
    import re
    pattern = ".*\.[fFh90]"
    files = [join(dp, f) for dp, dn, fn in walk(source_path) for f in fn]
    files = [f for f in files if re.search(pattern, f)]
    # Sorting the list to solve the random-like behaviour of walk
    files = list(sorted(files))
    return files


# Gets the filepath of the corresponding module
def match_module_and_filename(module, filenames):
    import re
    pattern = ".*/%s\.[fFh90]" % module
    matches = [fn for fn in filenames if re.match(pattern, fn)]
    return matches


def load_variable_list(filename):
    # Load list of variables
    from numpy import loadtxt
    variables = loadtxt(filename, dtype=int).tolist()
    if not isinstance(variables, list):
        variables = [variables]
    return variables


def load_intrinsics():
    package_directory = dirname(abspath(__file__))
    # Hardcoded path to file.
    with open(package_directory + "/../AdditionalFiles/fortran_intrinsics") as f:
        intrinsics = dict((intrinsic.split(',')[0].lower(), intrinsic.split(',')[1]) for intrinsic in f)

    return intrinsics


# Hardcoded list, this should be solved
list_of_intrinsics_2fix = ["max", "maxloc", "maxval", "min", "minloc", "minval", "epsilon",
                           "isnan", "count", "abs", "mod", "reshape",
                           "atanh", "sqrt", "log",
                           "sum",
                           "erfc",
                           "merge",
                           "dsqrt", "cmplx", "transfer",
                           "matmul", "dot_product"]

Fortran_builtins = ["dimension", "intent", "type",
                    "if", "elseif", "elsewhere", "while",
                    "allocate", "deallocate",
                    "write", "read", "open", "inquire", "close",
                    "where", "case", "character", "format", "flush", "rewind"]


list_of_key = ["dim", "mask", "kind", "back"]

comparison_operators = [">=", "<=", "==", "/=", ">", "<", ".not.", ".or.", ".and.", ".false.", ".true."]
# List of all the intrinsic
list_of_intrinsics = load_intrinsics()


def load_list_of_files_to_keep_unmodified(filename=None):
    if filename is None:
        package_directory = dirname(abspath(__file__))
        filename = package_directory + "/../AdditionalFiles/list_of_files_to_keep_unmodified.txt"
    # Hardcoded path to file.
    if isfile(filename):
        print("Loading list of exceptions from %s\n\n" % filename)
        with open(filename) as f:
            return [l.strip() for l in f if l.strip() and l.strip()[0] != "#"]
    else:
        return None


def store_variable_list(list_of_variables, filename, vault):
    # Save list of variables into a txt file
    # Sort and keep only uniq values
    list_of_variables = list(sorted(set(list_of_variables)))
    line_format = "%5i    # %20s %25s %20s\n"
    with open(filename, "w") as output_file:
        # Add header
        output_file.write("#%5s     %20s %25s %20s\n%s\n" % ("ID", "variable", "routine", "module", 100 * "#"))
        # Add variables
        for var_id in list_of_variables:
            v = vault.get_variable_by_id(var_id)
            output_file.write(line_format % (v.id, v.name, v.procedure.name, v.procedure.module.name))
