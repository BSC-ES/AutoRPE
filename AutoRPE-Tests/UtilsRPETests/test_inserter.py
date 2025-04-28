import pytest
import AutoRPE.UtilsRPE.Inserter as Inserter


def test_replace_variable_exact_match():
    # This is the line of code from NEMO
    fun_in = "znam = 'sye'//'_l'//zchar1   ;   z3d(:,:,:) = sye (:,:,jk,:)   ;   CALL iom_rstput( iter, nitrst, numriw, znam , z3d )"
    # This is the argument that we want to replace and its replacement
    piece_to_replace = "z3d"
    replacement = "REAL(z3d, dp)"
    # This is what the function actually gives
    fun_out = Inserter.replace_variable_exact_match(piece_to_replace, replacement, fun_in)
    # This is what it should give
    solution = "znam = 'sye'//'_l'//zchar1   ;   z3d(:,:,:) = sye (:,:,jk,:)   ;   CALL iom_rstput( iter, nitrst, numriw, znam , REAL(z3d, dp) )"
    assert fun_out == solution


def test_replace_variable_exact_match_2():
    # This is the line of code from NEMO
    fun_in = "CALL iom_rstput( iter, nitrst, numriw, 'sxice' , sxice  )"
    # This is the argument that we want to replace and its replacement
    piece_to_replace = "sxice"
    replacement = "REAL(sxice, dp)"
    # This is what the function actually gives
    fun_out = Inserter.replace_variable_exact_match(piece_to_replace, replacement, fun_in)
    # This is what it should give
    solution = "CALL iom_rstput( iter, nitrst, numriw, 'sxice' , REAL(sxice, dp)  )"
    assert fun_out == solution


def test_replace_variable_exact_match_arrays():
    import re
    strings = {
        # original_string : [piece_to_replace, replacement, solution]
        "  real(dp), dimension(6) :: vec1 = (/ 1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp /)" : ["(/ 1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp /)",
                                                                                                     "(/rpe_var( 52, 1.0_dp ), rpe_var( 52, 2.0_dp ), rpe_var( 52, 3.0_dp ), rpe_var( 52, 4.0_dp ), rpe_var( 52, 5.0_dp ), rpe_var( 52, 6.0_dp )/)",
                                                                                                     "  real(dp), dimension(6) :: vec1 = (/rpe_var( 52, 1.0_dp ), rpe_var( 52, 2.0_dp ), rpe_var( 52, 3.0_dp ), rpe_var( 52, 4.0_dp ), rpe_var( 52, 5.0_dp ), rpe_var( 52, 6.0_dp )/)"],
        "  real(dp), dimension(6) :: vec2 = [1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp]" : ["[1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp]",
                                                                                                 "[rpe_var( 52, 1.0_dp ), rpe_var( 52, 2.0_dp ), rpe_var( 52, 3.0_dp ), rpe_var( 52, 4.0_dp ), rpe_var( 52, 5.0_dp ), rpe_var( 52, 6.0_dp )]",
                                                                                                 "  real(dp), dimension(6) :: vec2 = [rpe_var( 52, 1.0_dp ), rpe_var( 52, 2.0_dp ), rpe_var( 52, 3.0_dp ), rpe_var( 52, 4.0_dp ), rpe_var( 52, 5.0_dp ), rpe_var( 52, 6.0_dp )]"]
    }

    for string in strings:
        assert re.sub(r"\s+", "", Inserter.replace_variable_exact_match(strings[string][0], strings[string][1], string)) == re.sub(r"\s+", "", strings[string][2])