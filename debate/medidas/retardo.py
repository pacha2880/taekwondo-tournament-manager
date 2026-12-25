import argparse
import asyncio


async def pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, delay: float) -> None:
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    async def deliver() -> None:
        while (item := await queue.get()) is not None:
            due, data = item
            if (wait := due - loop.time()) > 0:
                await asyncio.sleep(wait)
            writer.write(data)
            await writer.drain()
        writer.close()

    task = asyncio.create_task(deliver())
    try:
        while data := await reader.read(65536):
            queue.put_nowait((loop.time() + delay, data))
    except ConnectionError:
        pass
    queue.put_nowait(None)
    await asyncio.gather(task, return_exceptions=True)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--escucha", type=int, required=True)
    parser.add_argument("--destino", type=int, required=True)
    parser.add_argument("--ida-y-vuelta-ms", type=float, required=True)
    args = parser.parse_args()
    one_way = args.ida_y_vuelta_ms / 2000

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        up_reader, up_writer = await asyncio.open_connection("127.0.0.1", args.destino)
        await asyncio.gather(pump(reader, up_writer, one_way), pump(up_reader, writer, one_way), return_exceptions=True)

    server = await asyncio.start_server(serve, "127.0.0.1", args.escucha)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
