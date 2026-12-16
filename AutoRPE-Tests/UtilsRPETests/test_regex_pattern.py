import re
import pytest
from AutoRPE.UtilsRPE import RegexPattern

def test_regex_hardcoded_array():
    cases = [
        ' (/ llnon, llson, llean, llwen /)',
        ' (/ (zshift + REAL(ji,wp), ji = 1, jpi_crs*jpj_crs) /)',
        '(/sd(ju)%ln_tint/)',
        '(/ sdjf%cltype == \'monthly\' .OR. idy == 0 /)'
    ]
    for case in cases:
        array_match = re.match(RegexPattern.hardcoded_array, case)
        assert array_match.group().strip() == case.strip()


def test_regex_hardcoded_array_no_match():
    string = 'RESHAPE( (/pfield1d%val/), (/1,1,SIZE(pfield1d%val)/) )'
    array_match = re.match(RegexPattern.hardcoded_array, string)
    assert array_match is None


def test_regex_array_in_write_statement():
    string = '(iall_rank(idum) ,all_etime(idum),all_ctime(idum),zall_ratio(idum),idum=1, jpnij)'
    array_match = re.search(RegexPattern.array_in_write_statement, string)
    assert array_match.group() == string


def test_regex_array():
    cases = {
        'write(4001,*)TRIM(YAERO(j_ychem)%CNAME),TRIM(speclist(j_spec)%shortname)' : ['write(4001,*)', 'YAERO(j_ychem)', 'speclist(j_spec)']
    }
    for case in cases:
        matches = re.finditer(RegexPattern.array, case, re.I)
        matches = [match for match in matches]
        assert len(matches) == len(cases[case])
        for indx, match in enumerate(matches):
            # if name not in INTRINSICS (zelan lortu ????)
            assert match.group(0) == cases[case][indx]


def test_regex_is_call_to_function():
    from AutoRPE.UtilsRPE.BasicFunctions import remove_spaces
    cases_no = [
        '   SUBROUTINE asm_inc_init( Kbb, Kmm, Krhs )',
        '   call asm_inc_init( Kbb, Kmm, Krhs )',
        'TYPE(TATLAS), POINTER :: YRATLAS => NULL()'
    ]
    cases_yes = [
        ' asm_inc_init( Kbb, Kmm, Krhs )',
    ]
    # strings that should not match
    for case in cases_no:
        assert re.search(RegexPattern.call_to_function, remove_spaces(case), flags=re.I | re.MULTILINE) is None
    
    # strings that should match
    for case in cases_yes:
        assert re.search(RegexPattern.call_to_function, remove_spaces(case), flags=re.I | re.MULTILINE) is not None

def test_regex_is_call_to_subroutine():
    pattern = RegexPattern.subroutine_declaration
    cases = [
        '   subroutine planck_function_atmos(nlev,istartcol,iendcol, config, thermodynamics, PFRAC, planck_hl)',
        '   subroutine solver_spartacus_sw(nlev,istartcol,iendcol, config, single_level, thermodynamics, cloud, od, ssa, g, od_cloud, ssa_cloud, g_cloud, albedo_direct, albedo_diffuse, incoming_sw, flux)'
    ]
    for case in cases:
        assert re.search(pattern, case, flags=re.I) is not None

def test_regex_real_with_precision():
    string = 'real ( kind = rk ), parameter :: sigma = 10.0D+00'
    assert re.search(RegexPattern.real_with_precision_declaration_name, string, flags=re.I) is not None

def test_regex_real_with_precision_declaration():
    """
    Testing cases for which should be detected as a precision declaration.
    """
    pattern = RegexPattern.real_with_precision_declaration
    cases = [
        'REAL(wp), DIMENSION(:,:,:), ALLOCATABLE, PUBLIC :: real_calving',
        'real :: _calving(:,:,:) = 0._wp',
        'REAL(wp), ALLOCATABLE, DIMENSION(:) :: zreal1d',
        'REAL(wp), DIMENSION(ntsi-(nn_hls):ntei+(nn_hls),ntsj-(nn_hls):ntej+(nn_hls),jpk,jpts) :: zab'
    ]
    for case in cases:
        assert re.search(pattern, case, flags=re.I) is not None


def test_regex_real_with_precision_declaration_groups():
    """
    Testing cases for which should be detected as a precision declaration,
    checking that the groups are detected as well.
    """

    pattern = RegexPattern.real_with_precision_declaration
    cases = {
        'REAL(dp), DIMENSION(jpi,jpj,jpk,jpts,jpt), INTENT(inout) :: pts': "REAL(dp)",
        'REAL(wp) :: zta': 'REAL(wp)',
        'REAL(wp) :: zalfa': 'REAL(wp)'
    }
    for string, result in cases.items():
        match = re.search(pattern, string, flags=re.I)
        assert match is not None, f"No match for: {string}"
        groups = match.groups()
        assert len(groups) > 0, f"No groups captured for: {string}"
        assert groups[0] == result, f"Expected: {result}, Got: {groups[0]}"


def test_regex_real_with_precision_negative():
    """
    Testing cases for which shouldn't be detected as a precision declaration.
    """

    pattern = RegexPattern.real_with_precision_declaration
    cases = [
        'real_calving(ki,kj,kn)     = real_calving(ki,kj,kn) + pcalved / berg_dt'
    ]
    
    for case in cases:
        assert re.search(pattern, case, flags=re.I) is None
    

def test_regex_traditional_declaration_pattern():
    """
    Testing cases for which should be detected as a traditional declaration,
    checking that the groups are detected as well.
    """

    pattern = RegexPattern.traditional_declaration_pattern
    pattern = re.compile(pattern, re.I)

    cases = {
        'real ( kind = rk ) t(0:n)' : ("real", "t(0:n)"),
        'CHARACTER*(*) KNAME' : ("CHARACTER", "KNAME"),
    }

    for case, results in cases.items():
        ref_dtype, ref_variables = results
        match = pattern.match(case)
        dtype = match.group(1)  # Data type (real, integer, etc.)
        kind_len = match.group(2) if match.group(2) else ''  # Kind or length specifier
        dimension = match.group(3) if match.group(3) else ''  # Dimension attribute
        variables = match.group(4)
        assert variables is not None and ref_dtype == dtype and ref_variables == variables


def test_regex_traditional_declaration_pattern_negative():
    """
    Testing for cases that should not be detected as traditional declaration
    """
    # This is how it is checked if a line is a traditional declaration in the code
    def is_traditional_declaration(line: str, pattern: str) -> bool:
        # Ensure the line contains a type declaration and does NOT include "::"
        return pattern.match(line) and '::' not in line and not re.search(r"\bfunction\b", line, re.I)

    pattern = RegexPattern.traditional_declaration_pattern
    pattern = re.compile(pattern, re.I)
    cases = [
        '      real_calving(:,:,:) = 0._wp',
        "REAL(KIND=JPRB) FUNCTION TM5M7_FALL1( press, zmd, zvis, t, zdensair, densaer_p) result(vt)"
    ]
    for case in cases:
        #assert re.search(pattern, case, flags=re.I) is None
        assert not is_traditional_declaration(case, pattern)


def test_regex_regular_declaration_pattern_negative():
    """
    Testing for cases that should not be detected as variable declarations, like USE
    statements or generic subprograms that use `::` symbols.
    """
    pattern = r"^(?!\s*USE\b|\s*generic\b)(.*)::(.*)"
    cases = ["  USE, INTRINSIC :: IEEE_ARITHMETIC",
             "use, intrinsic :: iso_c_binding, only : c_int, c_char",
             "     generic :: get => get_real_scalar"]

    for case in cases:
        assert re.search(pattern, case, flags=re.I) is None


def test_regex_type_declarations():
    """
    Testing for cases that should be detected as type declarations but not
    variable declarations of that type.
    """
    pattern = r'^\s*\btype(,|)(?!\s*\().*(::|)\s+(\w+)'
    pattern = RegexPattern.type_declaration
    print(pattern, r'^\s*\btype(,|)(?!\s*\().*(::|)\s+(\w+)')
    cases_yes = [
        'TYPE TATLAS',
        'TYPE :: TDIMV'
        ]
    
    cases_no = [
        'TYPE (RANDOMNUMBERSTREAM) :: YD_RANDOM_STREAM_CA',
        'END TYPE TATLAS',
        'TYPE(TATLAS), POINTER :: YRATLAS => NULL()',
        'TYPE (TMCC) :: YRMCC'
        ]

    for case in cases_yes:
        assert re.search(pattern, case, flags=re.I) is not None
    
    for case in cases_no:
        assert re.search(pattern, case, flags=re.I) is None


def test_regex_pointer_declarations():
    """
    Testing for cases that should be detected as pointer declarations.
    """
    pattern = RegexPattern.pointers_assignation
    cases_yes = {
        'TYPE(TATLAS), POINTER :: YRATLAS => NULL()' : ("YRATLAS", "NULL()"),
    }
    cases_no = [
        '    generic   :: get => get_real_scalar, get_real_vector, get_real_matrix'
    ]
    for case in cases_yes:
        #assert re.search(pattern, case, flags=re.I) is not None
        match = re.search(pattern, case, flags=re.I)
        if match is not None:
            pointer = match.group(2).strip()
            pointed_object = match.group(3).strip() 
            assert pointer == cases_yes[case][0] and pointed_object == cases_yes[case][1]

    for case in cases_no:
        match = re.search(pattern, case, flags=re.I)
        if match:
            print(match.group(0))
        assert re.search(pattern, case, flags=re.I) is None
    

def test_regex_generic_procedure():
    """
    Testing for cases that should be detected as generic procedure declarations.
    """
    pattern = RegexPattern.generic_procedure
    cases_yes = {
        '  generic   :: get => get_real_scalar, get_real_vector, get_real_matrix' : ("get", "get_real_scalar, get_real_vector, get_real_matrix"),
    }
    cases_no = [
        'TYPE(TATLAS), POINTER :: YRATLAS => NULL()',
        'TYPE (TMCC) :: YRMCC',
    ]
    for case in cases_yes:
        match = re.search(pattern, case, flags=re.I)
        if match:
            main_procedure = match.group(3).strip()
            procedures = match.group(4).strip()
            assert main_procedure == cases_yes[case][0] and procedures == cases_yes[case][1]

    for case in cases_no:
        assert re.search(pattern, case, flags=re.I) is None


def test_regex_rpe_parameter_declaration():
    cases_yes = [

    ]
    cases_no = [
        'type(rpe_var), POINTER :: vct(:)=>NULL()'
    ]
    for string in cases_yes:
        assert re.search(RegexPattern.rpe_parameter_declaration, string, re.I)
    for string in cases_no:
        assert not re.search(RegexPattern.rpe_parameter_declaration, string, re.I)


def test_regex_enumerator():
    lines = {
        "enumerator :: A, B, C" : ["A", "B", "C"],
        "enumerator A, B, C" : ["A", "B", "C"],
        "enumerator :: red = 1, green = 2, blue = 3" : ["red", "green", "blue"]
    }
    for enum in lines:
        vars = re.search(RegexPattern.enumerator, enum, re.I).group(1).split(",")
        vars = [re.sub(r"\s+|=\s*\w+", "", var) for var in vars]
        assert vars == lines[enum]

def text_regex_external_function_declaration():
    import re

    declarations = {
        'INTEGER(KIND=C_INTPTR_T), EXTERNAL :: LOC_ADDR' : {'name': "LOC_ADDR", 'type' : "INTEGER", "kind" : "C_INTPTR_T"},
        'real, external :: func' : {'name': "func", 'type' : "real", "kind" : None},
        'real(KIND=JPRB), external   :: UTIL_WALLTIME' : {'name': "UTIL_WALLTIME", 'type' : "real", "kind" : "JPRB"}
    }
    for decl in declarations:
        external = re.search(RegexPattern.external_function_declaration, decl, re.I)
        _type, _kind, _name = external.groups()
        assert _type == declarations[decl]['type'] and _kind == declarations[decl]['kind'] and _name == declarations[decl]['name']

