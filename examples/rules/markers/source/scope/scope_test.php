<?php

// @scope: sample
$value = "sample";

class User
{
    // @scope: sample
    private string $title = "sample";

    public string $name = "sample";

    // @scope: sample
    public function save()
    {
        // @scope: sample
        $value = "sample";
    }
    
    /**
     * @scope: sample
     */
    public function load()
    {
        $value = "sample";
    }
}

/**
 * @scope: sample
 */
class Admin
{
    public function save()
    {
        $value = "sample";
    }
}