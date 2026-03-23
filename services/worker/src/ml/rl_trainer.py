"""PPO training for the NSE intraday trading environment.

Uses stable-baselines3 PPO with MlpPolicy. Does NOT implement
ModelTrainerProtocol (different interface -- RL training takes environment
data, not supervised (X, y) pairs). Registered separately in the training
pipeline.

QCLAW: Q-Logic layer (numpy + stable-baselines3 only, zero infra imports).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RLTrainingResult:
    """Result of PPO training run."""

    model: Any  # stable-baselines3 PPO instance
    total_timesteps: int
    params: dict[str, Any] = field(default_factory=dict)
    mean_reward: float = 0.0


_DEFAULT_PARAMS: dict[str, Any] = {
    "learning_rate": 3e-4,
    "n_steps": 2048,
    "batch_size": 64,
    "n_epochs": 10,
    "gamma": 0.99,
    "clip_range": 0.2,
    "ent_coef": 0.01,
    "vf_coef": 0.5,
    "max_grad_norm": 0.5,
}


class RLTrainer:
    """Train a PPO agent for NSE intraday trading.

    Does NOT implement ModelTrainerProtocol (different interface --
    RL training takes environment data, not (X, y) pairs).

    Usage
    -----
    >>> trainer = RLTrainer()
    >>> result = trainer.train(ohlcv_data, features, total_timesteps=100_000)
    >>> model = result.model
    >>> action, _ = model.predict(observation, deterministic=True)
    """

    @property
    def name(self) -> str:
        return "ppo_rl"

    def default_params(self) -> dict[str, Any]:
        """Return default PPO hyperparameters."""
        return dict(_DEFAULT_PARAMS)

    def train(
        self,
        ohlcv_data: np.ndarray,
        features: np.ndarray,
        total_timesteps: int = 100_000,
        params: dict[str, Any] | None = None,
        *,
        env_kwargs: dict[str, Any] | None = None,
    ) -> RLTrainingResult:
        """Train PPO agent on historical OHLCV data.

        Parameters
        ----------
        ohlcv_data:
            (n_bars, 5) array -- open, high, low, close, volume.
        features:
            (n_bars, 8) array -- pre-computed scale-invariant features.
        total_timesteps:
            Total environment steps for training.
        params:
            PPO hyperparameter overrides (merged with defaults).
        env_kwargs:
            Additional keyword arguments for TradingEnvironment constructor.

        Returns
        -------
        RLTrainingResult with trained model, hyperparams, and mean reward.

        Raises
        ------
        ImportError:
            If stable-baselines3 is not installed.
        """
        try:
            from stable_baselines3 import PPO
        except ImportError:
            logger.error(
                "stable-baselines3 not installed. "
                "Install with: pip install stable-baselines3"
            )
            raise

        from .rl_environment import TradingEnvironment

        # Build environment
        merged_env_kwargs = env_kwargs or {}
        env = TradingEnvironment(
            ohlcv_data=ohlcv_data,
            features=features,
            **merged_env_kwargs,
        )

        # Merge hyperparameters
        hp = {**self.default_params(), **(params or {})}

        model = PPO(
            "MlpPolicy",
            env,
            learning_rate=hp["learning_rate"],
            n_steps=hp["n_steps"],
            batch_size=hp["batch_size"],
            n_epochs=hp["n_epochs"],
            gamma=hp["gamma"],
            clip_range=hp["clip_range"],
            ent_coef=hp["ent_coef"],
            vf_coef=hp["vf_coef"],
            max_grad_norm=hp["max_grad_norm"],
            verbose=0,
        )

        logger.info(
            "Starting PPO training: %d timesteps, lr=%.1e, n_steps=%d",
            total_timesteps,
            hp["learning_rate"],
            hp["n_steps"],
        )

        model.learn(total_timesteps=total_timesteps)

        # Evaluate mean reward over 5 episodes
        mean_reward = self._evaluate(model, env, n_episodes=5)

        logger.info(
            "PPO training complete: %d timesteps, mean_reward=%.4f",
            total_timesteps,
            mean_reward,
        )

        return RLTrainingResult(
            model=model,
            total_timesteps=total_timesteps,
            params=hp,
            mean_reward=mean_reward,
        )

    def _evaluate(
        self,
        model: Any,
        env: Any,
        n_episodes: int = 5,
    ) -> float:
        """Evaluate trained model over n episodes, return mean total reward."""
        total_rewards: list[float] = []

        for _ in range(n_episodes):
            obs, _ = env.reset()
            episode_reward = 0.0
            done = False

            while not done:
                action, _ = model.predict(obs, deterministic=True)
                obs, reward, terminated, truncated, _ = env.step(int(action))
                episode_reward += reward
                done = terminated or truncated

            total_rewards.append(episode_reward)

        return float(np.mean(total_rewards)) if total_rewards else 0.0
