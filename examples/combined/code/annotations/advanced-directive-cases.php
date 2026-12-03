<?php

class AdvancedDirectiveExamples
{
    // @fire(error): fire-error
    public function fireError(): void
    {
        $value = "fire-error";
    }

    /*
     * @fire: block-fire
     */
    public function fireBlock(): void
    {
        $value = "block-fire";
    }

    // @fire(regex, info, >=2): /entry-\d+/
    public function fireCombined(): void
    {
        $first = "entry-1";
        $second = "entry-2";
    }

    // @fire(regex): /(alpha|beta)-\d+/
    public function fireAlternation(): void
    {
        $alpha = "alpha-1";
        $beta = "beta-2";
    }

    // @require(error): missing-error
    public function requireError(): void
    {
        $value = "present";
    }

    /*
     * @require: missing-block
     */
    public function requireBlock(): void
    {
        $value = "present";
    }

    // @require(regex, warning, >=2): /entry-\d+/
    public function requireCombined(): void
    {
        $first = "entry-1";
        $second = "entry-2";
    }

    // @require: missing-class
    public function requireClassScope(): void
    {
        $value = "present";
    }

    // @deny(error): present-error
    public function denyError(): void
    {
        $value = "present-error";
    }

    /*
     * @deny: present-block
     */
    public function denyBlock(): void
    {
        $value = "present-block";
    }

    // @deny(regex, info, >=2): /entry-\d+/
    public function denyCombined(): void
    {
        $first = "entry-1";
        $second = "entry-2";
    }

    // @deny: present-class
    public function denyClassScope(): void
    {
        $value = "other";
    }
}