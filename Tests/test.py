import unittest


class TestFunctionMethods(unittest.TestCase):

    def test_type_of_real_cast_with_double_specification(self):
        from AutoRPE.UtilsRPE.Functions import type_of_real_cast
        string = 'real((ssh(:,:,kmm)+ssh_ref)*tmask(:,:,1),dp)'
        self.assertEqual(type_of_real_cast(string), 'double')

    def test_type_of_real_cast_with_single_specification(self):
        from AutoRPE.UtilsRPE.Functions import type_of_real_cast
        string = 'real((ssh(:,:,kmm)+ssh_ref)*tmask(:,:,1),sp)'
        self.assertEqual(type_of_real_cast(string), 'single')

    def test_type_of_real_cast_no_specification(self):
        from AutoRPE.UtilsRPE.Functions import type_of_real_cast
        from AutoRPE.UtilsRPE.Functions import working
        string = 'real((ssh(:,:,kmm)+ssh_ref)*tmask(:,:,1))'
        self.assertEqual(type_of_real_cast(string), working)

    def test_separate_line_container_and_arguments_1(self):
        from AutoRPE.UtilsRPE.Functions import separate_line_container_and_arguments
        string = 'write(numicb,*) \'bergstep \',nktberg,\' send ns: \', ibergs_to_send_n, ibergs_to_send_s'

        line_container, arguments = separate_line_container_and_arguments(string=string)
        actual_arguments = ["'bergstep '", 'nktberg', "' send ns: '", ' ibergs_to_send_n', ' ibergs_to_send_s']
        actual_line_container = 'write(numicb,*) ###TOREPLACE###'

        self.assertTrue(line_container == actual_line_container and actual_arguments == arguments)

    def test_separate_line_container_and_arguments_2(self):
        from AutoRPE.UtilsRPE.Functions import separate_line_container_and_arguments
        string = "WRITE(cl_asmbkg, FMT='(A,\".nc\")' ) TRIM( c_asmbkg )"

        line_container, arguments = separate_line_container_and_arguments(string=string)
        actual_arguments = ['TRIM( c_asmbkg )']
        actual_line_container = 'WRITE(cl_asmbkg, FMT=\'(A,".nc")\' ) ###TOREPLACE###'

        self.assertTrue(line_container == actual_line_container and actual_arguments == arguments)

    def test_separate_line_container_and_arguments_3(self):
        from AutoRPE.UtilsRPE.Functions import separate_line_container_and_arguments
        string = "IF(lwp) WRITE(numout,'(a,i6,a,i2,a,i2,a,i8,a,i8,a,i8,a,i8)')                   ' =======>> 1/2 time step before the start of the run DATE Y/M/D = ',                   nyear, '/', nmonth, '/', nday, '  nsec_day:', nsec_day, '  nsec_monday:', nsec_monday, '                   nsec_month:', nsec_month , '  nsec_year:' , nsec_year"
        line_container, arguments = separate_line_container_and_arguments(string=string)
        condition = arguments[0].count("WRITE") == 0
        self.assertTrue(condition)

    def test_separate_line_container_and_arguments_4(self):
        from AutoRPE.UtilsRPE.Functions import separate_line_container_and_arguments
        string='IF( lwriter ) WRITE(numtime,*) \'        ===> W A R N I N G: \''
        line_container, arguments = separate_line_container_and_arguments(string=string)
        condition = arguments[0].count("WRITE") == 0
        self.assertTrue(condition)

    def test_separate_line_container_and_arguments_4(self):
        from AutoRPE.UtilsRPE.Functions import separate_line_container_and_arguments
        string='IF (ln_grid_search_lookup)WRITE(numout,*) \'      Grid search lookup file header                cn_gridsearchfile = \', cn_gridsearchfile'
        line_container, arguments = separate_line_container_and_arguments(string=string)
        condition = arguments[0].count("WRITE") == 0
        self.assertTrue(condition)

    def test_dimension_of_contents_1(self):
        from AutoRPE.UtilsRPE.Functions import dimension_of_contents
        self.assertEqual(dimension_of_contents("1.0"), 0)

    def test_dimension_of_contents_2(self):
        from AutoRPE.UtilsRPE.Functions import dimension_of_contents
        string = "real(  ( ( z3d(:,:,:) - e3t_0(:,:,:) ) / e3t_0(:,:,:) * 100 * tmask(:,:,:) ) ** 2  )"
        dimension = dimension_of_contents(string)
        self.assertEqual(dimension, 3)

    def test_dimension_of_contents_3(self):
        from AutoRPE.UtilsRPE.Functions import dimension_of_contents
        string = "e1e2t(:,:) * zfwf(:,:)"
        dimension = dimension_of_contents(string)
        self.assertEqual(dimension, 2)

    def test_add_val(self):
        # Need to be sure that same strings are not replaced twice
        pass

    def test_has_operations(self):
        from AutoRPE.UtilsRPE.Functions import has_operations
        string = 'SUM( a_i(:,:,:)%val - a_i_b(:,:,:)%val, dim=3 ) * r1_Dt_ice'
        self.assertTrue(has_operations(string))

    def test_has_operations_2(self):
        from AutoRPE.UtilsRPE.Functions import has_operations
        # Some cases that appear in NEMO
        cases = [
            'kndims=indims',
            'lduld=lluld',
            'kfillmode=jpfillnothing',
            'lsend=llsend2',
            'ktype = jp_i4',
            'pfillval=1.0_wp',

                 ]
        for case in cases:
            self.assertFalse(has_operations(case))

    def test_dimension_of_contents(self):
        from AutoRPE.UtilsRPE.Functions import dimension_of_contents
        cases = [
            ('SUM( a_i(:,:,:)%val - a_i_b(:,:,:)%val, dim=3 )', 2),
            ('SQRT( ( zs1(:,:)%val - zs2(:,:)%val )**2 + 4*zs12(:,:)%val**2 ) * zmsk00(:,:)', 2)
            ]
        for case, answer in cases:
            self.assertEqual(dimension_of_contents(case), answer)

    def test_replace_variable_exact_match(self):
        from AutoRPE.UtilsRPE.Functions import replace_variable_exact_match
        # This is the line of code from NEMO
        fun_in = "znam = 'sye'//'_l'//zchar1   ;   z3d(:,:,:) = sye (:,:,jk,:)   ;   CALL iom_rstput( iter, nitrst, numriw, znam , z3d )"
        # This is the argument that we want to replace and its replacement
        piece_to_replace = "z3d"
        replacement = "REAL(z3d, dp)"
        # This is what the function actually gives
        fun_out = replace_variable_exact_match(piece_to_replace, replacement, fun_in)
        # This is what it should give
        solution = "znam = 'sye'//'_l'//zchar1   ;   z3d(:,:,:) = sye (:,:,jk,:)   ;   CALL iom_rstput( iter, nitrst, numriw, znam , REAL(z3d, dp) )"
        self.assertEqual(fun_out, solution)

    def test_replace_variable_exact_match_2(self):
        from AutoRPE.UtilsRPE.Functions import replace_variable_exact_match
        # This is the line of code from NEMO
        fun_in = "CALL iom_rstput( iter, nitrst, numriw, 'sxice' , sxice  )"
        # This is the argument that we want to replace and its replacement
        piece_to_replace = "sxice"
        replacement = "REAL(sxice, dp)"
        # This is what the function actually gives
        fun_out = replace_variable_exact_match(piece_to_replace, replacement, fun_in)
        # This is what it should give
        solution = "CALL iom_rstput( iter, nitrst, numriw, 'sxice' , REAL(sxice, dp)  )"
        self.assertEqual(fun_out, solution)


if __name__ == '__main__':
    unittest.main()