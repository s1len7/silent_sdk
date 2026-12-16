@{
    # Setup scripts print progress to the console on purpose, and the
    # $global:SetupStepSkipped flag is the documented skip signal between
    # the entry point and its modules. Both rules only flag that design.
    ExcludeRules = @(
        'PSAvoidUsingWriteHost'
        'PSAvoidGlobalVars'
    )
}
