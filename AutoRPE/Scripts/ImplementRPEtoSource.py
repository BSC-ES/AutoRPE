############################################
# Takes as input preprocessed sources and substitutes all real declaration with RPE variables.
# Fixes all incoherence that can arise from these changes
# Produces a vault with the info on these new sources produced.
############################################
from AutoRPE.UtilsRPE.ImplementRPE import Implement_RPE
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision

from os import mkdir
from os.path import isdir
from shutil import rmtree


# Block-list
def load_list_of_files_to_keep_unmodified(filename):
    """"
    This function loads the paths of those files that should be kept unmodified. A list named
    'block-list' is return with the names (paths) of said files.
    """
    from os.path import isfile
    if isfile(filename):
        print("Loading list of exceptions from %s\n\n" % filename)
        with open(filename) as f:
            return [l.strip() for l in f if l.strip() and l.strip()[0] != "#"]
    else:
        return None


# Allow-list
def load_list_of_files_to_modify(filename, extension=[".f90"], relative_path=None):
    """
    This function loads the paths of those files that need to be modified (could be useful in case
    there are more files that should not be modified than files that need to be modified). It returns
    a list with the paths of those files, an 'allow-list': absolute path if no relative path is provided,
    relative path otherwise.
    """
    from os.path import isfile, join, relpath, splitext
    from os import listdir
    if isfile(filename):
        print("Loading list of files to modify from %s\n\n" % filename)
        with open(filename) as f:
            file_list = [l.strip() for l in f if l.strip() and l.strip()[0] != "#"]
        full_path_list = []
        for file in file_list:
            # We need to make sure that we save all of the paths of the files
            # and not just the path of the directory those files are in.
            # If its a file and matches the extension we simply add it to the list
            file_extension = splitext(file)[1]
            if isfile(file) and file_extension in extension:
                rel_file_path = relpath(file, relative_path)
                if relative_path is None:
                    rel_file_path = file
                full_path_list.append(rel_file_path)
            elif isdir(file):  # If its a directory we need to add all files to the list
                directory=file
                # We check all entries of the directory and add the entries to the list if the file exists
                for entry in listdir(directory):
                    file_extension = splitext(entry)[1]
                    if file_extension not in extension:
                        continue
                    file_path = join(directory, entry)
                    if isfile(file_path):
                        rel_file_path = relpath(file_path, relative_path)
                        if relative_path is None:
                            rel_file_path = file_path
                        full_path_list.append(rel_file_path)
        if len(full_path_list) != 0:
            return full_path_list
        else:
            return None

    else:
        return None


def get_list_of_files_to_keep_unmodified(input_sources_path, files_to_modify, extension=[".f90"], dirs_to_ignore=[], relative_path=True):
    """
    In the case we are loading the paths of the files that need to be modifed, we then
    need to create a block-list takin into account all files except for those in the
    allow-list, as this tool is thought to work this way.
    """
    from os import walk
    from os.path import join, relpath, splitext

    file_list = []
    if not isinstance(dirs_to_ignore, list):
        dirs_to_ignore = [dirs_to_ignore]
    for root, _, files in walk(input_sources_path):
        # Ignore roots that contain directories from the dirs_to_ignore path by checking if
        # any directory in dirst_to_ignore is a substring of root
        if any(dir in root for dir in dirs_to_ignore):
            continue
        for file in files:
            file_extension = splitext(file)[1]
            if file_extension in extension:
                path = join(root, file)
                if relative_path:
                    path = relpath(path, input_sources_path)
                file_list.append(path)

    # Now we need to remove the files that need to be modified from the total list
    # to obtain the list of files that must be kept unmodified
    if files_to_modify is None:
        return file_list

    file_list = list(set(file_list) - set(files_to_modify))
    return file_list


def load_list_of_real_to_keep_unmodified(filename):
    from os.path import isfile
    import AutoRPE.UtilsRPE.Error as Error
    list_to_return = []
    if isfile(filename):
        print("Loading list of exceptions from %s\n\n" % filename)
        with open(filename) as f:
            for l in f:
                if l.strip() and l.strip()[0] != "#":
                    data = l.strip().split(";")
                    list_to_return.append({
                        "var_name": data[0],
                        "module": data[1],
                        "derived_type": data[2]
                    })
        return list_to_return
    else:
        raise Error.ExceptionNotManaged("No black list file found")



def get_command_line_arguments():
    import argparse
    from AutoRPE.UtilsRPE.Error import PathType
    from os.path import isfile, abspath, dirname
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input-sources", required=True, type=PathType(exists=True, type='dir'),
                        help="Path to a folder that contains the preprocessed code source")
    parser.add_argument("-o", "--output-sources", default="SourcesWithRPE",
                        help="Path to the folder that will contain the AutoRPE implementation ")
    parser.add_argument("--database-name", default="vault.pkl",
                        help="Filename of the output database")
    parser.add_argument("--block-list-file",
                        default=dirname(abspath(__file__)) + "/../AdditionalFiles/list_of_files_to_keep_unmodified.txt",
                        help="Name of files that should maintain REAL variables declarations")
    parser.add_argument("--allow-list-file",
                        default=None,
                        help="Name of files that we need to modify.")
    parser.add_argument("--namelist-path", default="namelist_precisions",
                        help="Path to the output  Namelist that will specify all variable's precision")
    parser.add_argument("--extension", nargs="+", default=".f90",
                        help="Extension of the pre-processed sources")

    return parser.parse_args()


def main():
    args = get_command_line_arguments()

    path_to_input_sources = args.input_sources
    path_to_output_sources = args.output_sources
    output_vault = args.database_name
    namelist_path = args.namelist_path
    block_list_file = args.block_list_file
    allow_list_file = args.allow_list_file
    extension = args.extension

    # Make extension variable a list
    if not isinstance(extension, list):
        extension = [extension]
    extension = [f".{ext}" if not ext.startswith(".") else ext for ext in extension]

    # Set working precision
    VariablePrecision.set_working_precision('dp')
    # Paths to source folders
    if isdir(path_to_output_sources):
        rmtree(path_to_output_sources)
    mkdir(path_to_output_sources)

    print("Starting the implementation of the reduced precision emulator in:\n   %s\n\n" % path_to_input_sources)

    # If a list of files that NEED TO BE PROCESSED is provided, the one with files not to be processed will be ignored
    if allow_list_file is not None:
        preprocess_files_allowlist = load_list_of_files_to_modify(allow_list_file, extension)
        if preprocess_files_allowlist is None:
            raise Exception(f"Couldn't find files to modify from {allow_list_file} file.")
        preprocess_files_blocklist = get_list_of_files_to_keep_unmodified(path_to_input_sources, preprocess_files_allowlist,
                                                                          extension=extension, dirs_to_ignore="ifs_sp")
    else:
        preprocess_files_blocklist = load_list_of_files_to_keep_unmodified(block_list_file)

    # Format text + replace real declarations with type(rpe_var)
    vault = Implement_RPE(path_to_input_sources, path_to_output_sources, preprocess_files_blocklist)

    # Generate the namelist
    vault.generate_namelist_precisions(namelist_path)

    vault.save(output_vault)

if __name__ == "__main__":
    main()
