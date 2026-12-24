extends Node
## Makes what it is under a little bigger and smaller, all the time.

@export var more := 0.15
@export var seconds := 1.0

var _time := 0.0
var _parts := {}


func _ready() -> void:
	for n in get_parent().get_children():
		if n is Sprite2D or n is Polygon2D or n is MeshInstance3D:
			_parts[n] = n.scale
	if _parts.is_empty() and "scale" in get_parent():
		_parts[get_parent()] = get_parent().scale


func _process(delta: float) -> void:
	_time += delta
	for n in _parts:
		n.scale = _parts[n] * (1.0 + sin(_time * TAU / seconds) * more)
