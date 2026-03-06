# -*- coding: utf-8 -*-
"""Animation Scene JSON Schema definition and validation."""

SUPPORTED_TYPES = ["circle", "rect", "ellipse", "line", "arrow", "text", "image", "path", "group"]

SUPPORTED_EASINGS = [
    "linear", "easeInQuad", "easeOutQuad", "easeInOutQuad",
    "easeInCubic", "easeOutCubic", "easeInOutCubic",
    "easeOutBounce", "easeOutElastic", "easeOutBack", "spring",
]

ANIMATABLE_PROPS = ["x", "y", "opacity", "scale", "rotation", "r", "rx", "ry", "width", "height", "fill", "stroke", "fontSize"]

SCENE_SCHEMA = {
    "type": "object",
    "required": ["title", "canvas", "objects", "steps"],
    "properties": {
        "title": {"type": "string", "minLength": 1},
        "canvas": {
            "type": "object",
            "required": ["width", "height", "background"],
            "properties": {
                "width": {"type": "integer", "minimum": 200, "maximum": 1920},
                "height": {"type": "integer", "minimum": 200, "maximum": 1080},
                "background": {"type": "string"},
            },
        },
        "assets": {
            "type": "object",
            "patternProperties": {
                "^.*$": {"type": "string"},
            },
        },
        "objects": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["id", "type", "props", "initial"],
                "properties": {
                    "id": {"type": "string", "pattern": "^[a-zA-Z_][a-zA-Z0-9_]*$"},
                    "type": {"type": "string", "enum": SUPPORTED_TYPES},
                    "props": {
                        "type": "object",
                        "properties": {
                            "r": {"type": "number"},
                            "rx": {"type": "number"},
                            "ry": {"type": "number"},
                            "width": {"type": "number"},
                            "height": {"type": "number"},
                            "fill": {"type": "string"},
                            "stroke": {"type": "string"},
                            "strokeWidth": {"type": "number"},
                            "label": {"type": "string"},
                            "fontSize": {"type": "number"},
                            "fontFamily": {"type": "string"},
                            "src": {"type": "string"},
                            "x2": {"type": "number"},
                            "y2": {"type": "number"},
                            "points": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "required": ["x", "y"],
                                    "properties": {
                                        "x": {"type": "number"},
                                        "y": {"type": "number"},
                                    },
                                },
                            },
                            "children": {"type": "array"},
                        },
                    },
                    "initial": {
                        "type": "object",
                        "required": ["x", "y"],
                        "properties": {
                            "x": {"type": "number"},
                            "y": {"type": "number"},
                            "opacity": {"type": "number", "minimum": 0, "maximum": 1},
                            "scale": {"type": "number", "minimum": 0},
                            "rotation": {"type": "number"},
                        },
                    },
                },
            },
        },
        "steps": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["step", "title", "narration", "duration", "animations"],
                "properties": {
                    "step": {"type": "integer", "minimum": 1},
                    "title": {"type": "string"},
                    "narration": {"type": "string"},
                    "duration": {"type": "number", "minimum": 1, "maximum": 30},
                    "animations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["target", "to", "duration"],
                            "properties": {
                                "target": {"type": "string"},
                                "to": {
                                    "type": "object",
                                    "minProperties": 1,
                                },
                                "duration": {"type": "number", "minimum": 0.1, "maximum": 30},
                                "delay": {"type": "number", "minimum": 0, "default": 0},
                                "easing": {
                                    "type": "string",
                                    "enum": SUPPORTED_EASINGS,
                                    "default": "easeInOutCubic",
                                },
                            },
                        },
                    },
                    "math_expressions": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
            },
        },
        "color_scheme": {
            "type": "object",
            "properties": {
                "primary": {"type": "string"},
                "secondary": {"type": "string"},
                "accent": {"type": "string"},
                "text": {"type": "string"},
            },
        },
    },
}
