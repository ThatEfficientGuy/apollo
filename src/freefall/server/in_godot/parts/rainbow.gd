extends Node
## Changes the colour all the time.

@export var seconds := 3.0  # for all colours once

var _time := 0.0


func _process(delta: float) -> void:
	_time += delta
	var now := Color.from_hsv(fmod(_time / seconds, 1.0), 0.5, 1.0)
	if get_parent() is CanvasItem:
		get_parent().modulate = now
		return
	for n in get_parent().get_children():  # a background
		if n is ColorRect:
			n.color = now
		elif n is CanvasItem:
			n.modulate = now
