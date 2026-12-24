extends Node
## How fast the whole game goes: 1 is as it was, 0.5 is half.

@export var tempo := 1.0


func _ready() -> void:
	Engine.time_scale = tempo


func _exit_tree() -> void:
	Engine.time_scale = 1.0
