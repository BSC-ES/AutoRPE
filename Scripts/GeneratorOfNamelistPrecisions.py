############################################
# Purpose:
# This script takes a vault and creates a namelist_precisions for that vault.
#
# Inputs:
#
#    -v, --vault : Path to the vault.
#    -o, --output-namelist : name of output namelist to specify the precision of each variable.
#
############################################
from AutoRPE.UtilsRPE.Vault import load_vault
from AutoRPE.UtilsRPE.Error import PathType


def get_command_line_arguments():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("-v", "--vault", required=True, type=PathType(exists=True, type='file'),
                        help="Path to the vault.")
    parser.add_argument("-o", "--output-namelist", default="namelist_precisions",
                        help="Filename for the output namelist.")

    args = parser.parse_args()

    return args


if __name__ == "__main__":

    arguments = get_command_line_arguments()
    vault_path = arguments.vault
    output_filename = arguments.output_namelist

    vault = load_vault(vault_path)

    # Set the precision of all variables to 52 (double precision real)
    vault.set_precision_to(52)

    # Generate the namelist
    vault.generate_namelist_precisions(output_filename)
