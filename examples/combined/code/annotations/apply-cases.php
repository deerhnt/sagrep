<?php

class AnnotationApplyExamples
{
    // Select one component by ID.
    // @apply: annotation-sample-string
    public function one(): void
    {
        echo "sample";
    }

    // Select every component in the group.
    // @apply: {annotation-components}
    public function group(): void
    {
        echo "sample";
        echo "marker";
    }
}

// Apply the same component to a whole class.
// @apply: annotation-sample-string
class AnnotationApplyClassExample
{
    // Apply a component to one property.
    // @apply: annotation-sample-string
    public string $label = "sample";

    // Apply a component with an alternative nested rule shape.
    // @apply: annotation-literal-value
    public function literal(): void
    {
        $value = 42;
    }
}