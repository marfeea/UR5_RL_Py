import gym
import numpy as np
import math
from .armClient import ArmClient

#创建一个机械臂环境，并定义其中钩子函数
class ArmEnv(gym.Env):
    def __init__(self, ip_address, image_shape):
        self.image_shape = image_shape

        self.arm = ArmClient(ip=ip_address)
        self.observation_space = gym.spaces.Box(low=0,high=255,shape=self.image_shape, dtype=np.uint8)
        self.action_space = gym.spaces.Box(
            low=np.array([0.0, 0.0, 0.0], dtype=np.float32),
            high=np.array([1.0, 2.0 * np.pi, np.pi], dtype=np.float32),
            dtype=np.float32,
        )
        self.info = {"collision": False}

        self.dt = 0.5

    def step(self,action):
        self.do_action(action)
        obs, info = self.get_obs()
        reward, done = self.compute_reward()
        return obs, reward, done, info
        

    def do_action(self,action):
        lenth = action[0]

        x = math.sin(action[1])
        y = math.cos(action[1])

        z = math.cos(action[2])
        x *= math.sin(action[2])
        y *= math.sin(action[2])

        
        self.arm.move(lenth,x,y,z)

    def compute_reward(self):
        # TODO: 设计奖励函数
        reward = 0
        done = 0

        return reward, done

    def get_obs(self):
        obs = self.arm.getImages()
        return obs,self.info
    
    def is_collision(self):
        return self.arm.isCollision()
    
