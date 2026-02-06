import gym
import time

from stable_baselines3 import PPO
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.vec_env import DummyVecEnv, VecTransposeImage
from stable_baselines3.common.evaluation import evaluate_policy
from stable_baselines3.common.callbacks import EvalCallback
from gym.envs.registration import register
from .armEnv import ArmEnv


# 注册环境
register(
    id="arm_env", entry_point="scripts:ArmEnv",
)

# Create a DummyVecEnv，暂时是必要的，否则无法使用库内的learn函数
env = DummyVecEnv([lambda: Monitor(
    gym.make(
        "scripts:arm_env", 
        ip_address="127.0.0.1", 
        image_shape=(50,50,9)
    )
)])

# Wrap env as VecTransposeImage 对pytorch框架输入的适配
env = VecTransposeImage(env)

# Initialize PPO
model = PPO(
    'CnnPolicy', 
    env, 
    verbose=1, 
    seed=42, 
    device="cuda", 
    tensorboard_log="./tb_logs/", 
)




# Evaluation callback
callbacks = []
eval_callback = EvalCallback(
    env,
    callback_on_new_best=None,
    n_eval_episodes=4,
    best_model_save_path=".",
    log_path=".",
    eval_freq=1000,
)

callbacks.append(eval_callback)
kwargs = {}
kwargs["callback"] = callbacks

log_name = "ppo_run_" + str(time.time())

model.learn(
    total_timesteps=150000,
    tb_log_name=log_name,
    **kwargs
)

# Save policy weights
model.save("ppo_navigation_policy")
