"""
Reactor Entry Point
===================
Orchestrates the multi-process trading system.
"""
import multiprocessing
import time
import sys
import logging
from engine_data import run_data_engine
from engine_strategy import run_strategy_engine
from engine_execution import run_execution_engine

from loguru import logger

def configure_logging():
    logger.remove() # Remove default handler
    # Console handler
    logger.add(sys.stderr, format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{process.name}</cyan> | <level>{message}</level>")
    # File handler with rotation
    logger.add("logs/reactor_{time}.log", rotation="00:00", retention="10 days", level="INFO")

def main():
    # Configure main logger
    configure_logging()
    
    logger.info("Initializing Reactor System...")
    
    # Create communication queues
    market_queue = multiprocessing.Queue(maxsize=100)
    execution_queue = multiprocessing.Queue(maxsize=50)
    feedback_queue = multiprocessing.Queue(maxsize=50)
    
    # Define processes
    p_data = multiprocessing.Process(
        target=run_data_engine, 
        args=(market_queue, 1.0), 
        name="DataEngine"
    )
    
    p_strategy = multiprocessing.Process(
        target=run_strategy_engine, 
        args=(market_queue, execution_queue, feedback_queue), 
        name="StrategyEngine"
    )
    
    p_execution = multiprocessing.Process(
        target=run_execution_engine, 
        args=(execution_queue, feedback_queue), 
        name="ExecutionEngine"
    )
    
    processes = [p_data, p_strategy, p_execution]
    
    try:
        logger.info("Starting Processes...")
        for p in processes:
            p.start()
            logger.info(f"Started {p.name} (PID: {p.pid})")
            
        logger.info("System Operational. Press Ctrl+C to stop.")
        
        while True:
            # Monitor process health
            for p in processes:
                if not p.is_alive():
                    logger.critical(f"{p.name} died unexpectedly! Shutting down system.")
                    raise RuntimeError("Process Death")
            time.sleep(1)
            
    except (KeyboardInterrupt, RuntimeError):
        logger.info("Shutting down...")
        for p in processes:
            if p.is_alive():
                p.terminate()
                p.join(timeout=1.0)
                
        logger.info("Shutdown Compelte.")
        sys.exit(0)

if __name__ == "__main__":
    # Windows support for multiprocessing
    multiprocessing.freeze_support()
    main()
