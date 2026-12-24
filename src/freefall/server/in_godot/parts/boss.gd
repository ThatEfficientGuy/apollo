extends CharacterBody2D
## Moves to and fro and needs many hits. Its life is the bar above it.

@export var hits := 20
@export var far := 350.0
@export var seconds := 5.0  # for once to and fro

var _left := 0
var _time := 0.0
var _middle := Vector2.ZERO


func _ready() -> void:
	_left = hits
	_middle = position
	var zone := Area2D.new()
	zone.add_child($Shape.duplicate())
	add_child(zone)
	zone.area_entered.connect(_hit)


func _physics_process(delta: float) -> void:
	_time += delta
	position = _middle + Vector2(sin(_time * TAU / seconds) * far, 0)


func _hit(what: Area2D) -> void:
	if not what.is_in_group("shot"):
		return
	what.queue_free()
	_left -= 1
	queue_redraw()
	if _left <= 0:
		get_tree().call_group("score", "add", 10)
		queue_free()


func _draw() -> void:
	draw_rect(Rect2(-72, -96, 144, 12), Color.BLACK)
	draw_rect(Rect2(-70, -94, 140.0 * _left / hits, 8), Color.LIME_GREEN)
