<?php

// @require: hello
// @fire(1-3): abc

/**
 * @require: hello
 * @apply: {test}
 */
class Hello
{
   /**
    * @require: hello
    * @deny: bye
    */
    public function sayHello(string $name): string
    {
        return "Hello, {$name}.";
    }

    /**
    * @apply: rule1
    */
    public function sayHello2(string $name): string
    {
        return "Hello, {$name}.";
    }
}
