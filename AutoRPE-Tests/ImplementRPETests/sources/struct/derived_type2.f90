MODULE derived_type2
    IMPLICIT NONE

    PRIVATE
    PUBLIC :: dummy_routine2, DummyStruct2

    ! Define real kinds
    INTEGER, PARAMETER :: dp = SELECTED_REAL_KIND( 13, 300) !: single precision

    ! Define a derived type (struct) with real elements
    TYPE :: DummyStruct2
        REAL(dp)      :: A, B
        REAL(kind=dp) :: C
    END TYPE DummyStruct2

CONTAINS

    ! Subroutine to demonstrate usage of the DummyStruct
    SUBROUTINE dummy_routine2()
        IMPLICIT NONE
        TYPE(DummyStruct2) :: my_struct

        ! Assign values to the struct's components
        my_struct%A = 1.0
        my_struct%B = 3.0

        ! Perform a calculation and assign the result to another component
        my_struct%C = my_struct%A + my_struct%B

        ! Print the results
        PRINT *, "A =", my_struct%A
        PRINT *, "B =", my_struct%B
        PRINT *, "C = A + B =", my_struct%C
    END SUBROUTINE dummy_routine2

END MODULE derived_type2
