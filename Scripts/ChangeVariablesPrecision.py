import AutoRPE.UtilsRPE.postproc.UpdateVariablesPrecision as UpdateVariablesPrecision
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions


def get_command_line_arguments():
    import argparse
    from AutoRPE.UtilsRPE.Error import PathType
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-files", required=True, type=PathType(exists=True, type="dir"), nargs='+',
                        help="Path to the non preprocessed sources")
    parser.add_argument("--banned-variables", required=True, type=PathType(exists=True, type='file'),
                        help="Path to the filename with the list of variables")
    parser.add_argument("--used-variables", required=True, type=PathType(exists=True, type='file'),
                        help="Path to the filename with the list of variables")
    parser.add_argument("--vault", required=True, type=PathType(exists=True, type='file'),
                        help="Path to vault generated either from RPE implementation")
    parser.add_argument("-variable-precision", default="dp",
                        help="Precision specification at which the variables in the list will be set")

    return parser.parse_args()


if __name__ == "__main__":

    args = get_command_line_arguments()

    input_files = args.input_files
    banned_variables = args.banned_variables
    used_variables = args.used_variables
    vault_path = args.vault
    variable_precision = args.variable_precision

    # Propagate dependencies and add variables without ids keeping just unique values
    all_banned_variables = UpdateVariablesPrecision.get_var_to_convert(banned_variables, used_variables, vault_path)

    original_modules = BasicFunctions.load_sources(input_files, extension=[".F90", ".h90", ".f90"])

    # Change precision of variables in source code
    UpdateVariablesPrecision.update_variables_precision(original_modules, all_banned_variables, variable_precision)

    # Remove preprocessors cast added in previous implementation
    UpdateVariablesPrecision.remove_CAST(original_modules)

    # Save fixed sources
    for module in original_modules:
        module.save_file()
