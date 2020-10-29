from os.path import isdir, abspath
from os import listdir, mkdir
from shutil import rmtree
import networkx as nx


def get_command_line_arguments():
    """
    Returns a list of files that have been provided as a command line argument
    :return: list of files
    """

    # Parse and assert command line options
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("-v", "--vault", default=None,
                        help="name of the input vault pkl file, if any")
    parser.add_argument("-w", "--working-precision",  default=23,
                        help="The precision used for real numbers in the parsed code")
    parser.add_argument("-o", "--output-vault", default="vault.pkl",
                        help="Name of the output vault file")
    parser.add_argument("-t", "--omit-tracking", default=True, action="store_false",
                        help="Whether or not you are going to track dependency")
    parser.add_argument("-g", "--export-graph", default=False, action="store_true",
                        help="Whether or not you want to store the created graph")
    parser.add_argument("-s", "--input-source", default=None,
                        help="Path to input fortran files")

    args = parser.parse_args()

    if args.input_source is None and args.vault_path is None:
        parser.error("One of the arguments -s/--input-source or -v/--vault is mandatory")

    return args


if __name__ == "__main__":

    args = get_command_line_arguments()

    vault_path = args.vault
    wp = args.working_precision
    output_vault = args.output_vault
    path_to_input_sources = args.input_source
    export_graph = args.export_graph
    track = args.omit_tracking
    # New way of setting the proper working precision in all the libraries
    precisions = {52: "double", 23: "single"}
    import AutoRPE.UtilsRPE.precision_module as precision_module
    precision_module.working_precision = precisions[wp]
    from AutoRPE.UtilsRPE.MainFunctions import parse_sources, preprocess_sources
    from AutoRPE.UtilsRPE.Functions import load_vault
    from AutoRPE.UtilsRPE.track_dependecy import track_dependencies, propagate_dependencies
    print("Creating a database from sources found in:\n   %s\n\n" % path_to_input_sources)

    # In case no vault has been provided it will create it from the sources in the input sources folder
    if vault_path is None:
        # Paths to source folders
        # Path_to_input_sources
        path_to_preprocessed_sources = "./tmp_processedsources/"
        path_to_output_sources = "./tmp_outputsources/"
        if not isdir(path_to_preprocessed_sources):
            mkdir(path_to_preprocessed_sources)
        if not isdir(path_to_output_sources):
            mkdir(path_to_output_sources)
        # List of files that should not be processed, as red from "list_of_files_to_keep_unmodified.txt"
        preprocess_blacklist = listdir(path_to_input_sources)

        # Format text + replace real declarations with type(rpe_var)
        preprocess_sources(path_to_input_sources, path_to_preprocessed_sources, blacklist=preprocess_blacklist)

        # Obtain source information
        vault = parse_sources(path_to_preprocessed_sources, save_vault=False)
    else:
        vault = load_vault(vault_path)

    # Lookup table with the significant bits value that correspond to each precision specifier
    lookup_table = {'WP': wp, 'default': wp, '8': 52, 'dp': 52, 'sp': 23, 'fbsp': 23, 'fbdp': 52, 'wp': wp, 'KIND=dp': 52,
                    "KIND=wp": wp,  'kind=fbsp': 23, "kind=sp": 23, "kind=wp": wp, "KIND=8": 52,  "wp_out": 23}

    # Searching again through the sources to find the type (single or double) of each variable in the vault

    real_types = ["single", "double"]
    real_variables = [v for v in vault.variables if v.type in real_types]

    length = len(real_variables)

    # Assigning id and precision
    type_to_precision = {"single": 23, "double": 52}
    for index, var in enumerate(real_variables):
        var.id = index
        var.precision = type_to_precision[var.type]

    if track:
        # Track dependencies and propagate it
        # Create empty graph
        graph = nx.DiGraph()
        track_dependencies(path_to_preprocessed_sources, vault, graph=graph)
        if export_graph:
            nx.readwrite.gexf.write_gexf(graph, "./graph.gexf")
        propagate_dependencies(vault, graph=graph)

    # Save the vault with the variable precisions updated.
    # This workaround is needed to allow pickle to write the vault file
    import sys
    import pickle

    sys.setrecursionlimit(20000)
    pickle.dump(vault, open(output_vault, "wb"))
    print("Vault successfully dumped to ", abspath(output_vault))

    # Deleting temporary folders
    if isdir(path_to_preprocessed_sources):
        rmtree(path_to_preprocessed_sources)
    if isdir(path_to_output_sources):
        rmtree(path_to_output_sources)
