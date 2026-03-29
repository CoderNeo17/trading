from model import Stock


class Strategy:
    def __init__(self, stock=None):
        self.stock : Stock = stock
    
    def tick(self, tick):
        # Called on every market tick
        pass

    def end(self, cause: str):
        # Called when strategy stops
        pass