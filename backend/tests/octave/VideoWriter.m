function writer = VideoWriter(file, ~)
% Octave has no VideoWriter. This one keeps the frames, and close.m writes them with ffmpeg.
    writer = struct('file', file, 'FrameRate', 30);
end
