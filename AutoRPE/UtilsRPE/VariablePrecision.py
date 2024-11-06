# This module its only used to pass to the imported modules which is the working_precision.
# The working precision might differ in different scenarios:
# i.e. double precision when implementing the emulator, single precision when modifying the code.

# I'll keep double by default, so everything will work as before except in the places where we specifically change it
# Used in track dependency
type2precision = {"dp": 52, "sp": 23}
real_id = {'hp': 'hp', 'sp': 'sp', 'dp': 'dp', 'wp': 'wp'}
reduced_precision_id = {'hp': 'hp', 'sp': 'sp', 'wp': 'wp'}

# TODO not sure if this is the best way to do this but
lookup_table_nemo = {'default': 'wp', 'wp': 'wp', 'WP': 'wp',
                     '8': 'dp', 'dp': 'dp', 'fbdp': 'dp', 'jphook': 'dp', 'scripdp': 'dp',
                     '4': 'sp', 'sp': 'sp', 'fbsp': 'sp', 'wp_out': 'sp',
                     'hp': 'hp',
                    }

lookup_table_oifs = {'JPRB':'wp', 'jprb':'wp', 'JWRB':'wp', 'jwrb':'wp', 'wp':'wp', 'WP':'wp',
                     'JPRT':'sp', 'jprt':'sp', 'JPRS':'sp', 'jprs':'sp',
                     'JPRM':'sp', 'jprm':'sp', '4':'sp', 'sp':'sp', 'SP':'sp',
                     'JPRD':'dp', 'jprd':'dp', '8':'dp', 'dp':'dp', 'DP':'dp' ,
                     'JPHOOK':'dp', 'jphook':'dp', 'JWRU':'dp', 'jwru':'dp'
                     #'JPRH':'wp2', 'jprh':'wp2'
                     ,}

lookup_table = {'nemo': lookup_table_nemo, 'oifs': lookup_table_oifs}

# A string would not be updated correctly
value_of_working_precision = {'wp': 'dp'}

dictionary_of_possible_combination = {}
# RPE var combinations
dictionary_of_possible_combination[frozenset(["rpe_var", "complex"])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["dp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["sp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["wp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", real_id["hp"]])] = "rpe_var"
dictionary_of_possible_combination[frozenset(["rpe_var", "integer"])] = "rpe_var"

# Complex combinations
dictionary_of_possible_combination[frozenset(["complex", real_id["dp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", real_id["sp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", real_id["wp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", real_id["hp"]])] = "complex"
dictionary_of_possible_combination[frozenset(["complex", "integer"])] = "complex"

# Working precision combinations
dictionary_of_possible_combination[frozenset([real_id["wp"], "integer"])] = real_id["wp"]
dictionary_of_possible_combination[frozenset([real_id["wp"], "dp"])] = real_id["dp"]
dictionary_of_possible_combination[frozenset([real_id["wp"], "sp"])] = real_id["wp"]
dictionary_of_possible_combination[frozenset([real_id["wp"], "hp"])] = real_id["wp"]

# Double precision combinations
dictionary_of_possible_combination[frozenset([real_id["dp"], real_id["sp"]])] = real_id["dp"]
dictionary_of_possible_combination[frozenset([real_id["dp"], real_id["hp"]])] = real_id["dp"]
dictionary_of_possible_combination[frozenset([real_id["dp"], "integer"])] = real_id["dp"]

# Single precision combinations
dictionary_of_possible_combination[frozenset([real_id["sp"], "integer"])] = real_id["sp"]

# Half precision combinations
dictionary_of_possible_combination[frozenset([real_id["hp"], "integer"])] = real_id["hp"]


# Char combinations used to modify strings:
dictionary_of_possible_combination[frozenset(["char", "integer"])] = "char"


def set_working_precision(working_precision):
    # Set the value of the working precision
    value_of_working_precision['wp'] = working_precision

def type_are_equivalent(type1, type2, working_precision=None):
    if working_precision is None:
        working_precision = value_of_working_precision['wp']
    type_set = set([type1, type2])
    if len(type_set) == 1:
        return True
    # In case a variable is wp, and the other has the actual precision specified
    if 'wp' in type_set:
        type_set.remove("wp")
        type_set.add(working_precision)
        if len(type_set) == 1:
            return True
    return False
