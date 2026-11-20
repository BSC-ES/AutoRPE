import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision


def test_has_operations_1():
    string = 'SUM( a_i(:,:,:)%val - a_i_b(:,:,:)%val, dim=3 ) * r1_Dt_ice'
    assert NatureDeterminer.has_operations(string)


def test_has_operations_2():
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
        assert not NatureDeterminer.has_operations(case)


def test_has_operations_3():
    yes_cases = {
        "mat(x,y) + mat(z,t)" : ["mat(x,y)", "mat(z,t)"],
        '2**30+2**15' : ["2", "2"]
    }
    no_cases = [
        "mat(x+y)",
        'I@4TXLH1//L@0MPT'   # In fortran // is used for joining two strings (in this case the strings are masked)
    ]
    for case in yes_cases:
        operands = []
        assert NatureDeterminer.has_operations(case, operands)
        assert operands == yes_cases[case]
    for case in no_cases:
        assert not NatureDeterminer.has_operations(case)


def test_has_operations_4():
    """
    This one is mainly to make sure that the operands are correctly obtained
    when two operators are next to each other, and they are not mistaken with
    the string concatenator operator //.
    """
    yes_cases = {
        'r1_rcpi*(-r1_rhos*(e_s(:,:,jk,:)/v_s(:,:,:)*zlay_s)+rLfus)' : ["r1_rcpi", "r1_rhos", "e_s(:,:,jk,:)", "v_s(:,:,:)", "zlay_s", "rLfus"],
        'hu_0(:,:)*(1._wp+r3u(:,:,Kmm))' : ["hu_0(:,:)", "1._wp", "r3u(:,:,Kmm)"]
    }
    for string in yes_cases:
        operands = []
        assert NatureDeterminer.has_operations(string, operands) and operands == yes_cases[string]

def test_has_operations_5():
    """
    This test's goal is to check that the string is not modified (removed white spaces) when retrieving
    the operands, as this is causing some issues when doing replacements in strings.
    """
    cases = {
        "zCdN_f(:,:) * f_m_louis( zu, RiB(:,:), zCdN_f(:,:), zz0_f(:,:) )" : ["zCdN_f(:,:)",
                                                                              "f_m_louis( zu, RiB(:,:), zCdN_f(:,:), zz0_f(:,:) )"]
    }

    for string in cases:
        operands = []
        assert NatureDeterminer.has_operations(string, operands) and operands == cases[string]

def test_has_intrinsics():
    string = 'MAXVAL(zCu_cfl%val,dim=3)'
    assert NatureDeterminer.has_intrinsics(string)


def test_is_a_number():
    """
    Tests the function to determine if a statement corresponds to a number.
    """
    from AutoRPE.UtilsRPE.Classes.CaseInsensitiveUtils import CaseInsensitiveDictionary, CaseInsensitiveSet
    # We first need to expand the lookpu table, since right now it is not complete
    # (it is completed during the execution of the script).
    lookup_table = {
        'wp': 'wp', 'jprb': 'wp',
        'dp': 'dp', '8': 'dp',
        'sp': 'sp', '4': 'sp',
        'jprd': 'dp', 'jprm': 'sp', 'jphook': 'dp', 
    }
    integer_kinds = {'JPIT', 'JPIM', 'JPIS', 'JPIB'}

    VariablePrecision.lookup_table = CaseInsensitiveDictionary(lookup_table)
    VariablePrecision.integer_kinds = CaseInsensitiveSet(integer_kinds)

    print(VariablePrecision.lookup_table)
    strings = {
        # reals with kind specifier parameters
        '0.01_jprb': 'wp',
        '0.0_wp': 'wp',
        '1.0_jprd': 'dp',
        '14_jprm': 'sp',
        '1d-10_jprd': 'dp',
        '1e-4_dp': 'dp',
        '9.5_4': 'sp',
        '0.0_8': 'dp',
        '666._jprb': 'wp',
        '5_dp': 'dp',
        '7.e+3_wp': 'wp',
        # integers with kind specifier parameters
        '0_jpim': 'integer',
        # reals with precision specifiers
        '0.0': 'wp',
        '0.0d0': "dp",  # hau zegaitxik da wp????
        '0.0e10': 'wp',
        '1.6E-19': 'wp',
        "16d0": "dp",
        '1e2': 'wp',
        # integers with precision specifiers
        '0': 'integer',
        '1_4': 'integer',
        '5_8': 'integer',
        # non numbers
        'icomm': False,
        'llabort': False,
        'ierror': False,
    }

    for string, is_number in strings.items():
        print(string)
        assert NatureDeterminer.is_a_number(string) == is_number


def test_is_keyword_argument():
    not_cases = [
        'NDIMSLP=>YGFL%NDIMSLP',
        'NFLEVG=>YDDIMV%NFLEVG'
    ]
    yes_cases = {
        'i1=istartcol' : ['i1', 'istartcol'],
        'i2=iendcol' : ['i2', 'iendcol'],
        ' i2= iendcol' : ['i2', 'iendcol']
    }
    for case in not_cases:
        assert not NatureDeterminer.is_keyword_argument(case, [])
    
    for case in yes_cases:
        key_args = []
        assert NatureDeterminer.is_keyword_argument(case, key_args)
        assert key_args == yes_cases[case]


def test_is_logical_comparison():
    not_cases = [
        'NDIMSLP=>YGFL%NDIMSLP',
        'ZHOOK_HANDLE',
        'ptr => other_ptr(1 + (a == b))' # TODO: should this match as comparison operator?
    ]
    yes_cases = [
        "x > y", "x>= y", "m == .false.", "x /=y", "x < y"
    ]

    for case in not_cases:
        assert not NatureDeterminer.is_logical_comparison(case)
    
    for case in yes_cases:
        assert NatureDeterminer.is_logical_comparison(case)


def test_is_sliced():
    not_cases = [
        ["argument1", "argument2", "argument3"],
        ["index1", "index2"],
        ["argument1", "arg_array(a:b)"],
        ["arg_array(:end)"],
        ["arg_array(start:)"],
        ["arg_array(:)"],
        []
    ]

    yes_cases = [
        ["start:end"],
        ["start:"],
        [":end"],
        [":"]
    ]
    for case in not_cases:
        assert not NatureDeterminer.is_sliced(case)
    for case in yes_cases:
        assert NatureDeterminer.is_sliced(case)


def test_is_array():
    not_cases = [
        # gfortran does not allow this (expects array subscript):
        "name()",
        "function_call(arg1,s@tring1)",
        "function_call(a@)"
    ]
    yes_cases = [
        "array_name(start:end)",
        "array_name(start:)",
        "array_name(:end)",
        "array_name(:)",
    ]
    ambiguous_cases = [
        "name(a,b,c)",
        "name(x)",
        "function_call(array(:))", 
        "function_call(a, b, c(d:e))",
        "array(function_call())"
    ]

    for case in not_cases:
        assert not NatureDeterminer.is_array(case)
    for case in yes_cases:
        assert NatureDeterminer.is_array(case)
    for case in ambiguous_cases:
        assert NatureDeterminer.is_array(case) == "ambiguous"