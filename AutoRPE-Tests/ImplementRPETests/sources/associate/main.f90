program main
    !use person_module
    use data_mod
    use types_mod, only : sp, dp

    implicit none

    type(person_type) :: person
    real(kind=dp) :: height
    real(kind=sp) :: weight

    height = 1.786_dp
    weight = 75._sp

    call init_person(person, "Alice", 40, 3, height, weight)
    call print_info_1(person)
    associate(age => person%age, size => person%size)
        call print_info_2(person%name, age, size%height, size%weight)
    end associate

contains

    subroutine print_info_1(p)
        type(person_type), intent(in) :: p

        print*, "\n Info 1"
        associate(age => p%age, size=>p%size)
            print *, "Name: ", p%name
            associate(years => age%years)
                print *, "Age: ", years, "years and", age%months, "months"
            end associate
            associate(height=>size%height, weight=>size%weight)
                print *, "Size: ", height, "m and", weight, "kg"
            end associate
        end associate
    end subroutine print_info_1

    subroutine print_info_2(name, age, height, weight)
        character(len=*), intent(in)    :: name
        type(age_type), intent(in)      :: age
        real(kind=dp), intent(in)       :: height
        real(kind=sp), intent(in)       :: weight

        print*, "\n Info 2"
        print *, "Name: ", name
        print *, "Age: ", age%years, "years and", age%months, "months"
        print *, "Size: ", height, "m and", weight, "kg"

    end subroutine print_info_2

end program main