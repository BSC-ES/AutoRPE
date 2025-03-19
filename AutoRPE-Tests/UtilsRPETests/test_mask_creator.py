import pytest
import re
from AutoRPE.UtilsRPE import MaskCreator

def test_mask_arrays_and_structures():
    # Some of the strings are exactly the same except for the spaces.
    strings = [
        'WRITE(KOUTNO,*) REPEAT(Y@0,KDEPTH ) // C@Q65ZT4WN6ISIGQ8JTGEV49GW1UN',
        'write(4001,*) REPEAT(Y@0,KDEPTH ) noseke',
        'write(4001,*)REPEAT(Y@0,KDEPTH ) noseke',
        'write(4001,*)TRIM(YAERO(j_ychem)%CNAME),TRIM(speclist(j_spec)%shortname)'
    ]

    outputs = [
        'WRITE(KOUTNO,*) REPEAT(Y@0,KDEPTH ) // C@Q65ZT4WN6ISIGQ8JTGEV49GW1UN',
        'write(4001,*) REPEAT(Y@0,KDEPTH ) noseke',
        'write(4001,*)REPEAT(Y@0,KDEPTH ) noseke',
        'write(4001,*)TRIM(AAAAAAAAAAAAAAAAAAAA),TRIM(AAAAAAAAAAAAAAAAAAAAAAAAAA)'
    ]

    for indx, string in enumerate(strings):
        assert MaskCreator.mask_arrays_and_structures(string=string, only_structures=True) == outputs[indx]