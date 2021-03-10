# This module its only used to pass to the imported modules which is the working_precision.
# The working precision might differ in different scenarios:
# i.e. double precision when implementing the emulator, single precision when modifying the code.

# I'll keep double by default, so everything will work as before except in the places where we specifically change it
# Used in track dependency
type2precision = {"dp": 52, "sp": 23}
_wp = "dp"
real_types = ['sp', 'dp']
real_id = {'sp': 'sp', 'dp': 'dp', 'rpe_var': 'rpe', 'wp': _wp}
lookup_table = {'WP': _wp,
                'default': _wp,
                'kind=wp': _wp,
                'KIND=wp': _wp,
                'wp': _wp,
                '8': 'dp',
                'dp': 'dp',
                'KIND=dp': 'dp',
                'KIND=fbdp': 'dp',
                'KIND=8': 'dp',
                'sp': 'sp',
                'fbsp': 'sp',
                'kind=fbsp': 'sp',
                'kind=sp': 'sp',
                'KIND=fbsp': 'sp',
                'wp_out': 'sp'
                }


dictionary_of_possible_combination = {}
# RPE var combinations
dictionary_of_possible_combination[frozenset(["rpe_var", "complex"])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["dp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["sp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", "integer"])] = "rpe_var"

# Complex combinations
dictionary_of_possible_combination[frozenset(["complex", real_id["dp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", real_id["sp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", "integer"])] = "complex"


# Double precision combinations
dictionary_of_possible_combination[frozenset([real_id["dp"], real_id["sp"]])] = real_id["dp"]
dictionary_of_possible_combination[frozenset([real_id["dp"], "integer"])] = real_id["dp"]

# Single precision combinations
dictionary_of_possible_combination[frozenset([real_id["sp"], "integer"])] = real_id["sp"]


def set_working_precision(working_precision):
    # Set the name of the working precision
    _wp = working_precision
    real_id['wp'] = _wp
    for precision in ['WP', 'default', 'kind=wp', 'KIND=wp', 'wp']:
        lookup_table[precision] = _wp


