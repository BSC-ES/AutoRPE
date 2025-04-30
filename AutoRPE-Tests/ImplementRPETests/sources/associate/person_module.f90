module person_module
    implicit none

    integer, parameter :: sp = selected_real_kind(6,37)

    type :: person
        character(len=50) :: name
        integer :: age
        real(kind=sp) :: height  ! in metres
    end type person

    contains

    subroutine initialize_person(p, name, age, height)
        type(person), intent(out) :: p
        character(len=*), intent(in) :: name
        integer, intent(in) :: age
        real(kind=sp), intent(in) :: height

        p%name = name
        p%age = age
        p%height = height
    end subroutine initialize_person

end module person_module