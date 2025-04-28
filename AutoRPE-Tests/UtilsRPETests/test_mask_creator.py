import pytest
import re
from AutoRPE.UtilsRPE import MaskCreator

def test_mask_arrays_and_structures():
    # Some of the strings are exactly the same except for the spaces.
    strings = [
        'WRITE(KOUTNO,*) REPEAT(Y@0,KDEPTH ) // C@Q65ZT4WN6ISIGQ8JTGEV49GW1UN',
        'write(4001,*) REPEAT(Y@0,KDEPTH ) noseke',
        'write(4001,*)REPEAT(Y@0,KDEPTH ) noseke',
        'write(4001,*)TRIM(YAERO(j_ychem)%CNAME),TRIM(speclist(j_spec)%shortname)',
        'CALL SELF%YRMCC%PRINT(KDEPTH+2,KOUTNO)'
    ]

    outputs = [
        'WRITE(KOUTNO,*) REPEAT(Y@0,KDEPTH ) // C@Q65ZT4WN6ISIGQ8JTGEV49GW1UN',
        'write(4001,*) REPEAT(Y@0,KDEPTH ) noseke',
        'write(4001,*)REPEAT(Y@0,KDEPTH ) noseke',
        'write(4001,*)TRIM(AAAAAAAAAAAAAAAAAAAA),TRIM(AAAAAAAAAAAAAAAAAAAAAAAAAA)',
        'CALL SELF%YRMCC%PRINT(KDEPTH+2,KOUTNO)'
    ]

    for indx, string in enumerate(strings):
        assert MaskCreator.mask_arrays_and_structures(string=string, only_structures=True) == outputs[indx]

def test_mask_keyword():
    cases = {
        "real(dp), dimension(6) :: vec1 = (/ 1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp /)" : ["(/ 1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp /)",
                                                                                                   "real(dp), dimension(6) :: vec1 = (/ 1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp /)"],
        "real(dp), dimension(6) :: vec1 = [1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp]"     : ["[1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp]",
                                                                                                   "real(dp), dimension(6) :: vec1 = [1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp]"]
                                                                                                 
    }

    for string in cases:
        dict_of_substitutions = {}
        assert MaskCreator.mask_keyword(string, cases[string][0], dict_of_substitutions) == cases[string][1]