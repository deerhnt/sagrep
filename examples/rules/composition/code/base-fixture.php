<?php

class BaseFixture
{
    public function value(): string
    {
        return "base-fixture";
    }

    public function examples(): array
    {
        return [
            "normal", "class-value", "base-shared-target", "override-shared-target",
            "inline-method-value marker", "block-method-value marker",
        ];
    }
}
