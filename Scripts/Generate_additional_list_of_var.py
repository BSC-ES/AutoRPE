from AutoRPE.UtilsRPE.Functions import load_vault, save_variable_list, load_variable_list
import pickle
import sys

import re

if __name__ == "__main__":
    # Getting Command line options
    from optparse import OptionParser
    parser = OptionParser()
    parser.add_option("-v", "--vault", dest="vault_path", default="./vault_same_as.pkl", metavar="FILE")
    parser.add_option("-i", "--input-list", dest="path_input_list", default="./list_for_G.txt", metavar="FILE")
    parser.add_option("-p", "--output-list", dest="path_to_output_list", default="list_of_additional_var.txt", metavar="FILE")

    (options, args) = parser.parse_args()
    vault_path = options.vault_path
    path_to_input_list = options.path_input_list
    path_to_output_list = options.path_to_output_list


    if path_to_input_list is None and vault_path is None:
       print("\nOne of the arguments -s/--input-source or -v/--vault is mandatory\n")
       parser.print_help()
       exit(1)

    print("Creates a list of additional variables that needs change in precision to be ble to compile")
    
    # In case no vault has been provided it will create it from the sources in the input sources folder
    # path_to_preprocessed_sources = "./tmp_processedsources/"
    vault = load_vault(vault_path)
    try:
        same_as = vault.variables[0].same_as
    except AttributeError:
        print("this vault has not been created with the script ScriptToGenerateVault.py")
        exit(1)
    id_in_list = load_variable_list(path_to_input_list)
    list_of_additional_var_id = []
    for id in id_in_list:
        var = vault.get_variable_by_id(id)
        for additional_var in var.same_as:
            if additional_var.id:
                list_of_additional_var_id.append(additional_var.id)



    save_variable_list(list_of_additional_var_id, 'equivalent_ids', vault)
