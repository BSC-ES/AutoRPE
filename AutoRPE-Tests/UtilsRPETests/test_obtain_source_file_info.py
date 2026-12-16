import AutoRPE.UtilsRPE.ObtainSourceFileInfo as ObtainSourceFileInfo
import AutoRPE.UtilsRPE.AttributeParser as AttributeParser
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision


def test_find_function_type_from_header_1():
    header = 'RECURSIVE FUNCTION nodal_factort( kformula ) RESULT( zf )'
    var_declaration = [
        'INTEGER, INTENT(in) ::   kformula',
        'type(rpe_var)            ::   zf',
        'type(rpe_var)            :: zs',
        'type(rpe_var)            :: zf1',
        'type(rpe_var)            :: zf2',
        'CHARACTER(LEN=3)         ::   clformula',
    ]
    ret_type, ret_val = ObtainSourceFileInfo.find_function_type_from_header(header, var_declaration)
    expected_retval = [None, 'zf']
    assert [ret_type, ret_val] == expected_retval


def test_find_function_type_from_header_2():
    header = '   type(rpe_var) function bdy_segs_surf(phu, phv)'
    var_declaration = [
        'type(rpe_var), DIMENSION(jpi,jpj), INTENT(in)  :: phu',
        'type(rpe_var), DIMENSION(jpi,jpj), INTENT(in)  :: phv',
        'INTEGER             :: igrd',
        'INTEGER             :: ib_bdy',
        'INTEGER             :: ib',
        'INTEGER , POINTER   :: nbi',
        'INTEGER , POINTER   :: nbj',
        'type(rpe_var), POINTER   :: zflagu',
        'type(rpe_var), POINTER   :: zflagv',
    ]
    ret_type, ret_val = ObtainSourceFileInfo.find_function_type_from_header(header, var_declaration)
    expected_retval = ['rpe_var', 'bdy_segs_surf']
    assert [ret_type, ret_val] == expected_retval


def test_find_function_type_from_header_3():
    header = '   function dia_ptr_alloc()'
    var_declaration = [
        'INTEGER               ::   dia_ptr_alloc',
        'INTEGER, DIMENSION(3) ::   ierr',
    ]
    ret_type, ret_val = ObtainSourceFileInfo.find_function_type_from_header(header, var_declaration)
    expected_retval = [None, 'dia_ptr_alloc']
    assert [ret_type, ret_val] == expected_retval


def _test_find_function_type_from_header_4():
    header = '   REAL(KIND=JPRB) FUNCTION TM5M7_FALL1( press, zmd, zvis, t, zdensair, densaer_p) result(vt)'
    var_declaration =  [
        'REAL(KIND=JPRB), INTENT(IN) :: press',
        'REAL(KIND=JPRB), INTENT(IN) :: zmd',
        'REAL(KIND=JPRB), INTENT(IN) :: zvis',
        'REAL(KIND=JPRB), INTENT(IN) :: t',
        'REAL(KIND=JPRB), INTENT(IN) :: zdensair',
        'REAL(KIND=JPRB), INTENT(IN) :: densaer_p',
        'REAL(KIND=JPRB) :: zlair'
    ]
    ret_type, ret_val = ObtainSourceFileInfo.find_function_type_from_header(header, var_declaration)
    expected_retval = [VariablePrecision.lookup_table["JPRB"], 'TM5M7_FALL1'.lower()]
    assert [ret_type, ret_val] == expected_retval


def test_find_function_type_from_header_5():
    header = '   function planck_function(wavelength, temperature)'
    var_declaration = [
        'real(jprb), intent(in) :: wavelength',
        'real(jprb), intent(in) :: temperature',
        'real(jprb) :: planck_function'
    ]
    ret_type, ret_val = ObtainSourceFileInfo.find_function_type_from_header(header, var_declaration)
    expected_retval = [None, 'planck_function']
    assert [ret_type, ret_val] == expected_retval


# This is not exactly an ObtainSourceFileInfo function, but it is called by it hehe
def test_parse_dimension_attribute():
    """
    Tests the function that returns the dimension of a variable (0 if scalar, 1 if vector, 2 if matrix, etc.)
    """
    # Each tuple of the list attributes_variable corresponds to a declaration.
    # First item of the tuple is the string of attributes (dimension, intent, etc.), the second  is the name of the variable.
    dimension_attributes = [
        ('dimension(config%n_g_sw, config%nregions, config%nregions)', 3),
        ('DIMENSION (config%n_g_sw, config%nregions, config%nregions)', 3)
    ]

    for attr in dimension_attributes:
        assert AttributeParser.parse_dimension_attribute(attr[0]) == attr[1]


def test_get_subroutine_name():
    """
    Not a subroutine
    """
    strings = {
        'SUBROUTINE SURRTAB' : "SURRTAB",
        'SUBROUTINE SURDI(YDERDI)' : "SURDI",
        'SUBROUTINE ABOR1(CDTEXT)' : "ABOR1",
        'SUBROUTINE ABOR1FL(CDFILE, KLINENUM, CDTEXT)' : "ABOR1FL"
    }
    for string in strings.keys():
        subroutine_name = string.split("(")[0].split()[1]
        assert subroutine_name == strings[string]
    

def test_deduce_precision():
    cases = {
        "kind ( 1.0D+00 )": "dp",
        "kind(1.0) ": "sp",
        "kind (1.0E0)": "sp",
        "SELECTED_INT_KIND(2)": "integer",
        "SELECTED_INT_KIND(4)": "integer",
        "SELECTED_INT_KIND(9)": "integer",
        "SELECTED_INT_KIND(12)": "integer",
        "SELECTED_REAL_KIND(2,1)": "hp",
        "SELECTED_REAL_KIND(4,2)": "hp",
        "SELECTED_REAL_KIND(6,37)": "sp",
        "SELECTED_REAL_KIND(13,300)": "dp"
    }
    for declaration, precision in cases.items():
        assert precision == ObtainSourceFileInfo.deduce_precision(declaration)

def _test_is_number():
    cases_yes = ["1.0", "17", "189."]
    cases_no = ["a", "156q"]

    for case in cases_yes:
        assert ObtainSourceFileInfo.is_number(case)
    
    for case in cases_no:
        assert not ObtainSourceFileInfo.is_number(case)