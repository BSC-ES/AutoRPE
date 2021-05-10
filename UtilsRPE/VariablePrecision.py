# This module its only used to pass to the imported modules which is the working_precision.
# The working precision might differ in different scenarios:
# i.e. double precision when implementing the emulator, single precision when modifying the code.

# I'll keep double by default, so everything will work as before except in the places where we specifically change it
# Used in track dependency
type2precision = {"dp": 52, "sp": 23}
real_id = {'sp': 'sp', 'dp': 'dp', 'wp': 'wp'}
lookup_table = {'WP': 'wp',
                'default': 'wp',
                'kind=wp': 'wp',
                'KIND=wp': 'wp',
                'wp': 'wp',
                '8': 'dp',
                'dp': 'dp',
                'KIND=dp': 'dp',
                'kind=dp': 'dp',
                'KIND=fbdp': 'dp',
                'KIND=8': 'dp',
                'sp': 'sp',
                'fbsp': 'sp',
                'kind=fbsp': 'sp',
                'kind=sp': 'sp',
                'KIND=fbsp': 'sp',
                'wp_out': 'sp',
                '4': 'sp'
                }

# A string would not be updated correctly
value_of_working_precision = {'wp': 'dp'}

dictionary_of_possible_combination = {}
# RPE var combinations
dictionary_of_possible_combination[frozenset(["rpe_var", "complex"])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["dp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["sp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["wp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", "integer"])] = "rpe_var"

# Complex combinations
dictionary_of_possible_combination[frozenset(["complex", real_id["dp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", real_id["sp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", real_id["wp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", "integer"])] = "complex"

# Working precision combinations
dictionary_of_possible_combination[frozenset([real_id["wp"], "integer"])] = real_id["wp"]
dictionary_of_possible_combination[frozenset([real_id["wp"], "dp"])] = real_id["dp"]
dictionary_of_possible_combination[frozenset([real_id["wp"], "sp"])] = real_id["wp"]

# Double precision combinations
dictionary_of_possible_combination[frozenset([real_id["dp"], real_id["sp"]])] = real_id["dp"]
dictionary_of_possible_combination[frozenset([real_id["dp"], "integer"])] = real_id["dp"]

# Single precision combinations
dictionary_of_possible_combination[frozenset([real_id["sp"], "integer"])] = real_id["sp"]


def set_working_precision(working_precision):
    # Set the value of the working precision
    value_of_working_precision['wp'] = working_precision


def type_are_equivalent(type1, type2):
    type_set = set([type1, type2])
    if len(type_set) == 1:
        return True
    # In case a variable is wp, and the other has the actual precision specified
    if 'wp' in type_set:
        type_set.remove("wp")
        type_set.add(value_of_working_precision['wp'])
        if len(type_set) == 1:
            return True
    return False
