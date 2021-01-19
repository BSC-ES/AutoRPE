from AutoRPE.UtilsRPE.SourceManager import load_vault, store_variable_list, load_variable_list
from optparse import OptionParser


def translate_vault(list1, path1, path2, output_filename, print_id_not_found=False):
    vault01 = load_vault(path1)
    vault02 = load_vault(path2)
    list_of_equivalent_id = []
    list_of_jon_doe = []
    id_in_list = load_variable_list(list1)
    variables01 = [vault01.get_variable_by_id(id) for id in id_in_list]
    variables02 = [var for var in vault02.variables if var.id]
    for var01 in variables01:
        name01 = var01.name
        procedure01 = var01.procedure.name
        module01 = var01.procedure.module.name
        var_found = False
        for var02 in variables02:
            id02 = var02.id
            name02 = var02.name
            procedure02 = var02.procedure.name
            module02 = var02.procedure.module.name
            if name02 == name01 and procedure02 == procedure01 and module02 == module01:
                list_of_equivalent_id.append(id02)
                variables02.remove(var02)
                var_found = True
                break
        if not var_found and print_id_not_found:
            for var02 in variables02:
                id02 = var02.id
                name02 = var02.name
                if name02 == name01:
                    list_of_jon_doe.append(id02)

    if output_filename is not False:
        print("Saving translated list into %s" % output_filename )
    store_variable_list(list_of_equivalent_id, output_filename, vault02)
    if print_id_not_found and len(list_of_jon_doe):
        not_found_filename = "ids_not_found.txt"
        print("Saving list of missing variables in %s" % not_found_filename )
        store_variable_list(list_of_jon_doe, not_found_filename, vault02)


if __name__ == "__main__":
    # Usage message
    help_text = """
    This script is intended to allow to translate a list of variables from one vault to another.
    It requires the arguments --list, --origin-vault and --destination-vault.
    """
    parser = OptionParser(usage=help_text)
    parser.add_option("--list", dest="list1")
    parser.add_option("-o", "--output-list", dest="output_filename", default=False, metavar="FILE")
    parser.add_option("--origin-vault",  dest="path1")
    parser.add_option("--destination-vault",  dest="path2")
    parser.add_option("-v", "--verbose", dest="print_id_not_found", default=False, action="store_true",
                      help="print variables not found to list")
    (options, args) = parser.parse_args()

    list1 = options.list1
    path1 = options.path1
    path2 = options.path2
    if not list1 or not path1 or not path2:
       parser.print_help()
       exit(1)
    print_id_not_found = options.print_id_not_found
    output_filename = options.output_filename

    translate_vault(list1, path1, path2, output_filename, print_id_not_found)
