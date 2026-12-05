"""Start the offline web app: python -m me_toolbox.web [port]"""
import sys

from me_toolbox.web.server import serve

if __name__ == '__main__':
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
