module data_mod

    use types_mod

    implicit none

contains
    subroutine init_person(person, name, years, months, person_height, person_weight)
        type(person_type), intent(out)  :: person
        character(len=*), intent(in)    :: name
        integer, intent(in)             :: years, months
        real(kind=dp), intent(in)       :: person_height
        real(kind=sp), intent(in)       :: person_weight

        person%name = name
        person%age%years = years
        person%age%months = months

        associate(size => person%size)
            size%height = person_height
            size%weight = person_weight
        end associate
        
    end subroutine init_person

end module data_mod