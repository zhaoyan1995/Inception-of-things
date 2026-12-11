from iot_deploy.commands import check_tools
from iot_deploy.config import REQUIRED_TOOLS


def main() -> None:
    print("=== IoT Bonus Deployment ===")
    print("Checking dependencies...")
    check_tools(REQUIRED_TOOLS)
    print("All required tools are installed.")

if __name__ == "__main__":
    main()
