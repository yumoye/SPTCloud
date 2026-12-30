function close(varargin)
% Closes a video, or a figure as usual.
    global frames
    if ~nargin || ~isstruct(varargin{1})
        delete(varargin{:});
        return
    end
    writer = varargin{1};
    folder = tempname();
    mkdir(folder);
    for k = 1:numel(frames)
        imwrite(frames{k}, sprintf('%s/%04d.png', folder, k));
    end
    command = 'ffmpeg -nostdin -loglevel error -y -framerate %d -i "%s/%%04d.png" -c:v ffv1 "%s"';
    assert(system(sprintf(command, writer.FrameRate, folder, writer.file)) == 0);
    confirm_recursive_rmdir(false, 'local');
    rmdir(folder, 's');
end
