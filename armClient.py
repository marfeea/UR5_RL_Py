from .socketClient import MsgpackRpcClient

class ArmClient:
    def __init__(self,ip,port = 9000):
        if (ip == ""):
            ip = "127.0.0.1"
        self.client = MsgpackRpcClient(ip, port, timeout=5.0)
        self.client.call("test")

    def move(self,lenth,x,y,z):
        self.client.call_async("move",lenth,x,y,z)
    
    def getImages(self):
        res = self.client.call("getImageInput")
        # TODO 处理返回结果
        print(res)
        return res
    

    def isCollision(self):
        return self.client.call("isCollection")
