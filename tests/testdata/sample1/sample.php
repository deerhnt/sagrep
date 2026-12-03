<?php
/** ID-910 file doc comment */
// ID-900 comment at file level
const GLOBAL_TEXT = "ID-001";

class UserService
{
    /** ID-911 class doc comment */
    // ID-901 comment in class
    const CLASS_TEXT = "none";

    public function fetch(int $id): string
    {
        /** ID-912 method doc comment */
        // ID-902 comment in method
        return "ID-101 // ID-102"; // ID-903 trailing comment
    }

    public function delete(int $id): string
    {
        return "none";
    }
}

class OrderService
{
    public function fetch(int $id): string
    {
        return "ID-201";
    }
}

function helper(): string
{
    return "ID-301";
}
