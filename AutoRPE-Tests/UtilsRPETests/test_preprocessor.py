import AutoRPE.UtilsRPE.preprocess.Preprocessor as Preprocessor
from AutoRPE.UtilsRPE.Classes.SourceFile import SourceFile as SourceFile

def test_merge_lines():
    """
    Tests that the `merge_lines` function works properly and does not remove `&` symbols
    that are not used for line-merging purposes, like in the following cases:
    """
    file = SourceFile("aaa", "aaa")  # create source file object to save lines to

    # original piece of code with "&" symbols for multiple lines + namelist references
    examples = [
                '      IF( itest == 0 ) THEN',
                "         cltest = '&nl1 itest=1/'//csp//'&nl2 itest=2/'",
                '         READ(cltest(MAX(INDEX(cltest,"&nl1 "),1):),nl1,IOSTAT=ios);CALL ctl_nam(ios,"nl1 (test)",.TRUE.)',
                "         IF( itest /= 1 ) CALL ctl_stop( 'load_nml: failure to read a namelist-group record from an internal file' )",
                '         READ(cltest(MAX(INDEX(cltest,"&nl2 "),1):),nl2,IOSTAT=ios);CALL ctl_nam(ios,"nl2 (test)",.TRUE.)',
                "         IF( itest /= 2 ) CALL ctl_stop( 'load_nml: failure to read the second namelist-group record stored in an internal',    &",
                "            &                            'file',                                                                                &",
                "            &                            '--> a workaround can be activated by fully rebuilding the executable after the',      &",
                '            &                            "    addition of \'-Dkey_nomultnlg\' to the \'%FPPFLAGS\' value in the architecture",      &',
                "            &                            '    configuration file' )",
                '      END IF'
    ]
    # piece of code with merged lines
    examples_merged = [
                '      IF( itest == 0 ) THEN',
                "         cltest = '&nl1 itest=1/'//csp//'&nl2 itest=2/'\n",
                '         READ(cltest(MAX(INDEX(cltest,"&nl1 "),1):),nl1,IOSTAT=ios);CALL ctl_nam(ios,"nl1 (test)",.TRUE.)\n',
                "         IF( itest /= 1 ) CALL ctl_stop( \'load_nml: failure to read a namelist-group record from an internal file' )",
                '         READ(cltest(MAX(INDEX(cltest,"&nl2 "),1):),nl2,IOSTAT=ios);CALL ctl_nam(ios,"nl2 (test)",.TRUE.)\n',
                '         IF( itest /= 2 ) CALL ctl_stop( \'load_nml: failure to read the second namelist-group record stored in an internal\', \'file\', \'--> a workaround can be activated by fully rebuilding the executable after the\', "    addition of \'-Dkey_nomultnlg\' to the \'%FPPFLAGS\' value in the architecture", \'    configuration file\' )\n',
                '', '', '', '', '      END IF']

    # store unmerged lines as source file lines
    file.lines = examples
    # merge lines
    Preprocessor.merge_lines(file)

    assert examples_merged == file.lines