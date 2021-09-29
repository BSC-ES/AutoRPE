import AutoRPE.UtilsRPE.PostProc.AddCast as AddCast
import AutoRPE.UtilsRPE.Vault as Vault
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.PostProc.UpdateVariablesPrecision as UpdateVariablesPrecision


def get_command_line_arguments():
    import argparse
    from AutoRPE.UtilsRPE.Error import PathType
    parser = argparse.ArgumentParser()
    parser.add_argument("--preprocessed-input-files", required=True, type=PathType(exists=True, type="dir"), nargs='+',
                        help="Path to the preprocessed sources")
    parser.add_argument("--original-input-files", required=True, type=PathType(exists=True, type="dir"), nargs='+',
                        help="Path to the non preprocessed sources")
    parser.add_argument("--banned-variables", required=True, type=PathType(exists=True, type='file'),
                        help="Path to the filename with the list of variables")
    parser.add_argument("--analysis-variables", required=True, type=PathType(exists=True, type='file'),
                        help="Path to the filename with the list of variables")
    parser.add_argument("--vault", default=None, type=PathType(exists=True, type="file"),
                        help="For debug purposes")

    return parser.parse_args()


if __name__ == "__main__":

    args = get_command_line_arguments()

    banned_variables = args.banned_variables
    analysis_variables = args.analysis_variables
    vault_path = args.vault
    preprocessed_input_files = args.preprocessed_input_files
    original_input_files = args.original_input_files
    vault = args.vault

    # Set working precision to double, since it is the only way the code works for now
    VariablePrecision.set_working_precision('dp')
    if vault is None:
        vault = Vault.create_database(preprocessed_input_files, extension=".f90")
    else:
        # This is useful when debugging and it is not needed to generate a vault at every run
        vault = Vault.load_vault(vault)

    # Propagate dependencies and add non analyzed variables
    all_banned_variables = UpdateVariablesPrecision.get_var_to_convert(banned_variables, analysis_variables, vault)
    #
    # Update precision in the database
    for var in all_banned_variables:
        var.type = 'dp'

    # Set working precision to single, so as to find the needed fixes
    VariablePrecision.set_working_precision('sp')

    # Generate a dictionary with the list of call to fix, and an additional list of variables to put to dp
    list_of_variables, dictionary_of_cast, reshape_fix = AddCast.get_cast_dictionary(vault)

    # Load files that will be modified
    original_modules = BasicFunctions.load_sources(original_input_files, extension=[".F90", ".h90", ".f90"])

    # Update the precision of variables in original files
    UpdateVariablesPrecision.update_variables_precision(original_modules, list_of_variables+all_banned_variables)

    # Remove preprocessors cast added in previous implementation
    UpdateVariablesPrecision.remove_CAST(original_modules)

    # Add needed casts
    fixed_modules = AddCast.add_casts(original_modules, dictionary_of_cast)

    # Save fixed sources
    for module in fixed_modules:
        module.save_file()
