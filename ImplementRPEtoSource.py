# Import classes from RPE_Utils
from RPE_Utils import parse_sources, process_sources, RemoteFolder, assign_sbits_to_rpe_variables, load_vault, \
    insert_variable_precision_after_routine_call, create_read_precisions_module_and_add_to_file, Counter

if __name__ == "__main__":
    # Starting

    # Path to sources folders
    path_to_input_sources = "./InputSources/"
    path_to_preprocessed_sources = "./PreprocessedSources/"
    path_to_output_sources = "./OutputSources/"

    # The vault is the database that will contain the information of the sources
    vault = None

    # Blacklist of files that should not be processed
    preprocess_black_list = None
    # NEMO blacklist
    preprocess_black_list = ["timing.f90", "wrk_nemo.f90", "iom.f90", "iom_nf90.f90", "iom_rstdimg.f90", "lib_mpp.f90",
                             "lbcnfd.f90", "iom_ioipsl.f90", "icblbc.f90", "obs_mpp.f90", "iom_def.f90"]

    # The code is first processed to replace real declarations with type(rpe_var)
    process_sources(path_to_input_sources, path_to_preprocessed_sources, vault, preprocess_blacklist=preprocess_black_list)

    # The code is parsed to obtain source information
    parse_sources(path_to_preprocessed_sources)

    # We load the code information into the vault
    vault = load_vault()

    # Process again the sources to fix call to functions, read/write, ...
    process_sources(path_to_preprocessed_sources, path_to_output_sources, vault, preprocess_blacklist=preprocess_black_list)

    # Insert precision specification
    var_counter = assign_sbits_to_rpe_variables(path_to_output_sources, vault=vault)
    # var_counter = Counter()
    insert_variable_precision_after_routine_call(path_to_output_sources, vault=vault, counter=var_counter)

    # Add the read_precisions module into a file (should be accessible for all the other modules)
    create_read_precisions_module_and_add_to_file(path_to_output_sources, "par_kind.f90", vault=vault)

