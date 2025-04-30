program main
    use person_module
    implicit none

    type(person) :: alice

    call initialize_person(alice, "Alice", 26, 1.68)
    call print_information(alice)

contains

    subroutine print_information(p)
        type(person), intent(in) :: p

        associate(n => p%name, a => p%age, h => p%height)
            print*, "Name:   ", n
            print*, "Age:    ", a
            print*, "Height: ", h
        end associate
    end subroutine print_information

end program main