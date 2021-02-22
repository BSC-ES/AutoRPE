import unittest
import AutoRPE.UtilsRPE.Getter as Getter
from AutoRPE.UtilsRPE.SourceManager import preprocess_sources, parse_sources, load_vault
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision

from os import mkdir
from os.path import isdir
from shutil import rmtree

class TestGetter(unittest.TestCase):

    def _prepare_vault(self, path_to_input_sources=None, vault_path=None):
        path_to_preprocessed_sources = "./tmp_processedsources/"
        # In case no vault has been provided it will create it from the sources in the input sources folder
        if vault_path is None:
            # Paths to source folders
            # Path_to_input_sources
            if not isdir(path_to_preprocessed_sources):
                mkdir(path_to_preprocessed_sources)
            # Format text + replace real declarations with type(rpe_var)
            preprocess_sources(path_to_input_sources, path_to_preprocessed_sources)
            # Obtain source information
            vault = parse_sources(path_to_preprocessed_sources, save_vault=True)
            # Remove generated folder
            rmtree(path_to_preprocessed_sources)
        else:
            vault = load_vault(vault_path)

        return vault

    @classmethod
    def setUpClass(cls) -> None:
        cls.vault = cls._prepare_vault(cls, path_to_input_sources='../ScriptsTests/pp_vault_files/')

    def test_get_function_type(self):

        procedure = self.vault.modules[1].procedures[0]

        with open('../ScriptsTests/pp_vault_files/testFile.f90') as f:
            lines = [l.strip() for l in f]

        self.assertEqual(Getter.get_function_type(lines[10], procedure, self.vault), 'integer') # LOG
        self.assertEqual(Getter.get_function_type(lines[11], procedure, self.vault), 'integer') # INT
        self.assertEqual(Getter.get_function_type(lines[12], procedure, self.vault), 'complex') # CMPLX
        self.assertEqual(Getter.get_function_type(lines[13], procedure, self.vault), 'char') # TRIM
        self.assertEqual(Getter.get_function_type(lines[14], procedure, self.vault), 'logical') # PRESENT
        self.assertEqual(Getter.get_function_type(lines[15], procedure, self.vault), 'pointer') # C_LOC
        self.assertEqual(Getter.get_function_type(lines[16], procedure, self.vault), 'rpe_var') # RPE
        self.assertEqual(Getter.get_function_type(lines[17], procedure, self.vault), VariablePrecision.wp) # RPE

    def test_type_of_real_cast_with_double_specification(self):
        string = 'real((ssh(:,:,kmm)+ssh_ref)*tmask(:,:,1),dp)'
        self.assertEqual(Getter.get_type_of_real_cast(string), 'double')

    def test_type_of_real_cast_with_single_specification(self):
        string = 'real((ssh(:,:,kmm)+ssh_ref)*tmask(:,:,1),sp)'
        self.assertEqual(Getter.get_type_of_real_cast(string), 'single')

    def test_type_of_real_cast_no_specification(self):
        from AutoRPE.UtilsRPE.VariablePrecision import wp
        string = 'real((ssh(:,:,kmm)+ssh_ref)*tmask(:,:,1))'
        self.assertEqual(Getter.get_type_of_real_cast(string), wp)

    def test_dimension_of_contents_1(self):
        import AutoRPE.UtilsRPE.Getter as Getter
        self.assertEqual(Getter.get_dimension_of_contents("1.0"), 0)

    def test_dimension_of_contents_2(self):
        import AutoRPE.UtilsRPE.Getter as Getter
        string = "real(  ( ( z3d(:,:,:) - e3t_0(:,:,:) ) / e3t_0(:,:,:) * 100 * tmask(:,:,:) ) ** 2  )"
        dimension = Getter.get_dimension_of_contents(string)
        self.assertEqual(dimension, 3)

    def test_dimension_of_contents_3(self):
        import AutoRPE.UtilsRPE.Getter as Getter
        string = "e1e2t(:,:) * zfwf(:,:)"
        dimension = Getter.get_dimension_of_contents(string)
        self.assertEqual(dimension, 2)

    def test_dimension_of_contents(self):
        import AutoRPE.UtilsRPE.Getter as Getter
        cases = [
            ('SUM( a_i(:,:,:)%val - a_i_b(:,:,:)%val, dim=3 )', 2),
            ('SQRT( ( zs1(:,:)%val - zs2(:,:)%val )**2 + 4*zs12(:,:)%val**2 ) * zmsk00(:,:)', 2)
        ]
        for case, answer in cases:
            self.assertEqual(Getter.get_dimension_of_contents(case), answer)



if __name__ == '__main__':
    unittest.main()