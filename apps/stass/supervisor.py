"""Own a user-scoped service mutex and receive graceful Windows shutdown events."""
import argparse
import asyncio
from contextlib import ExitStack
import logging
import os
import socket
import threading

import uvicorn

from runtime_state import RuntimeState, installation_lock
from runtime_control import bind_listener, event_api, event_name, listen_addresses
from video_covers import COVER_PATH


LISTENER_CLOSE_TIMEOUT = 5


def omit_signed_cover_urls(record):
    return not (isinstance(record.args, tuple) and len(record.args) == 5
                and str(record.args[2]).partition('?')[0] == COVER_PATH)


class StudioServer(uvicorn.Server):
    async def _wait_tasks_to_complete(self):
        # Uvicorn has already closed the listeners and requested connection shutdown.
        # Let in-flight requests finish before closing remaining TCP transports.
        logger = logging.getLogger('uvicorn.error')
        if self.server_state.tasks:
            logger.info('Waiting for STASS requests to finish')
        while self.server_state.tasks and not self.force_exit:
            await asyncio.sleep(0.1)
        for listener in self.servers:
            if hasattr(listener, 'close_clients'):
                listener.close_clients()
        try:
            await asyncio.wait_for(
                asyncio.gather(*(listener.wait_closed() for listener in self.servers)), LISTENER_CLOSE_TIMEOUT)
        except TimeoutError:
            logger.warning('STASS listener cleanup timed out after request drain')
            for listener in self.servers:
                if hasattr(listener, 'abort_clients'):
                    listener.abort_clients()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True)
    args = parser.parse_args()
    runtime = RuntimeState(args.root)
    state = runtime.read()
    # Separate lifetime lock: the management lock must remain available for stop.
    with installation_lock(runtime.root / 'config' / 'service-owner', 0):
        kernel = event_api()
        handle = kernel.CreateEventW(None, True, False, event_name(state))
        if not handle:
            raise RuntimeError('Cannot create service shutdown event')
        server = StudioServer(uvicorn.Config('service:app', host='127.0.0.1', port=state['port'], proxy_headers=False))
        logging.getLogger('uvicorn.access').addFilter(omit_signed_cover_urls)
        finished = threading.Event()
        def wait():
            while not finished.is_set():
                if kernel.WaitForSingleObject(handle, 200) == 0:
                    server.should_exit = True
                    return
        watcher = threading.Thread(target=wait, daemon=True)
        watcher.start()
        try:
            with ExitStack() as stack:
                sockets = []
                for address in listen_addresses(os.environ.get('STASS_LAN_ADDRESS')):
                    sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
                    bind_listener(sock, address, state['port'])
                    sock.listen(server.config.backlog)
                    sockets.append(sock)
                from snv_mount import attach_listeners
                from service import app
                attach_listeners(stack, server, sockets, runtime.root / 'config', state, app,
                                 os.environ.get('STASS_LAN_ADDRESS'))
                server.run(sockets=sockets)
        finally:
            finished.set()
            watcher.join()
            kernel.CloseHandle(handle)


if __name__ == '__main__':
    main()
