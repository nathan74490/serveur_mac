from machine import Pin, ADC
from sensor import *
import json

class JoystickWirings:

    def __init__(self, pinX, pinY, pinButton):
        self.pinX = pinX
        self.pinY = pinY
        self.pinButton = pinButton

    @staticmethod
    def default():
        return JoystickWirings(pinX=34, pinY=35, pinButton=25)


class JoystickState(SensorState):    
    
    def __init__(self, x=0, y=0, button=False):
        self.x = x
        self.y = y
        self.button = button

    def __str__(self):
        return "X: {}, Y: {}, Button: {}".format(self.x, self.y, self.button)

    def to_json(self):
        return json.dumps({"x": self.x, "y": self.y, "button": self.button})

class Joystick(Sensor):

    def __init__(self, wiring:JoystickWirings, on_clicked_button_function = None):
        # Axes
        self.x = ADC(Pin(wiring.pinX))
        self.y = ADC(Pin(wiring.pinY))
        self.on_clicked_button_function =on_clicked_button_function

        # Config ADC
        self.x.atten(ADC.ATTN_11DB)
        self.y.atten(ADC.ATTN_11DB)
        self.x.width(ADC.WIDTH_12BIT)
        self.y.width(ADC.WIDTH_12BIT)

        # Bouton
        self.btn = Pin(wiring.pinButton, Pin.IN, Pin.PULL_UP)
        self.state = JoystickState()

    def read(self):
        x_val = self.x.read()
        y_val = self.y.read()
        pressed = not self.btn.value()
        
        self.state = JoystickState(x_val, y_val, pressed)

        if pressed and self.on_clicked_button_function:
            self.on_clicked_button_function(self)
        # Invert because button is active low
        return self.state    
    

