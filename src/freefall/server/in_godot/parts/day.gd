extends CanvasModulate
## Day and night, one after the other.

@export var seconds := 30.0  # for one day

var _time := 0.0


func _process(delta: float) -> void:
	_time += delta
	color = Color.WHITE.lerp(Color(0.25, 0.28, 0.5), (1 - cos(_time * TAU / seconds)) / 2)
