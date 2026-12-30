function sptcloud_visualize(paramsFile, folder)
% Draw the tracks that SPTnet found, and the true ones if the data has them, on the test videos.
% Adapted from SPTnet, (C) 2025-2026 Cheng Bi, Purdue University. See NOTICE.
    p = jsondecode(fileread(paramsFile));
    truth = load(p.test_data_file);
    result = load(p.inference_output_file);
    if ~isfield(truth, 'timelapsedata')
        error('%s has no variable named timelapsedata.', p.test_data_file);
    end
    if ~isfield(result, 'obj_estimation')
        error('%s is not an output file of SPTnet.', p.inference_output_file);
    end
    [height, width, frames, videos] = size(truth.timelapsedata);
    [found, ~, queries, foundFrames] = size(result.obj_estimation);
    if found ~= videos || foundFrames ~= frames
        error('The inference output does not belong to this test dataset.');
    end

    threshold = 0.90;     % detection probability
    minimumFrames = 5;    % shorter tracks are not shown
    maximumDiffusion = 0.5;
    boxSize = 5;
    half = [width height] / 2;
    % From cyan over amber to pink, all bright on black. The true tracks are red.
    anchors = [94 234 212; 251 191 36; 244 114 182] / 255;
    colors = interp1(linspace(0, 1, 3), anchors, linspace(0, 1, max(queries, 2)));
    if ~exist(folder, 'dir'), mkdir(folder); end
    [~, name] = fileparts(p.inference_output_file);
    fig = figure('Visible', 'off', 'Color', 'k', ...
        'InvertHardcopy', 'off', 'Position', [100 100 640 640]);
    axes('Parent', fig, 'Position', [0 0 1 1]);

    for n = 1:min(videos, p.number_of_test_videos)
        movie = double(truth.timelapsedata(:, :, :, n));
        movie = (movie - min(movie(:))) / max(max(movie(:)) - min(movie(:)), eps);
        detected = reshape(result.obj_estimation(n, 1, :, :), queries, frames) >= threshold;
        % From [-1, 1] to pixels. The first pixel of MATLAB is 1.
        X = reshape(result.estimation_xy(n, :, :, 1), queries, frames) * half(1) + half(1) + 1;
        Y = reshape(result.estimation_xy(n, :, :, 2), queries, frames) * half(2) + half(2) + 1;

        target = fullfile(folder, sprintf('%s_%d.avi', name, n));
        writer = VideoWriter([target '.part.avi']);
        writer.FrameRate = 5;
        open(writer);
        for t = 1:frames
            cla;
            image(repmat(movie(:, :, t), [1 1 3]));
            axis image off;
            hold on;
            if isfield(truth, 'traceposition')
                for k = 1:size(truth.traceposition, 2)
                    track = double(truth.traceposition{n, k});
                    if isempty(track) || isnan(track(t, 1)), continue; end
                    label = sprintf('H=%.2f, D=%.2f', truth.Hlabel{n, k}, truth.Clabel{n, k});
                    % The simulation measures positions from the center of the image.
                    draw_track(track(:, 1) + half(1) + 1, track(:, 2) + half(2) + 1, t, ...
                        [1 0 0], 'x', label, boxSize);
                end
            end
            for q = find(detected(:, t)' & sum(detected, 2)' >= minimumFrames)
                x = X(q, :);
                y = Y(q, :);
                x(~detected(q, :)) = nan;
                y(~detected(q, :)) = nan;
                label = sprintf('H=%.2f, D=%.2f', result.estimation_H(n, q), ...
                    result.estimation_C(n, q) * maximumDiffusion);
                draw_track(x, y, t, colors(q, :), 'o', label, -boxSize);
            end
            hold off;
            writeVideo(writer, print(fig, '-RGBImage', '-r96'));
        end
        close(writer);
        movefile([target '.part.avi'], target);
        fprintf('Saved %s\n', target);
    end
    close(fig);
    disp('The visualization has finished.');
end

function draw_track(x, y, t, color, marker, label, offset)
    plot(x, y, '-o', 'MarkerSize', 2, 'Color', color, 'LineWidth', 2, 'MarkerFaceColor', color);
    plot(x(t), y(t), marker, 'MarkerSize', 14, 'Color', color, 'LineWidth', 2);
    text(x(t), y(t) + offset * 0.8, label, 'Color', color, 'FontSize', 12, ...
        'HorizontalAlignment', 'center', 'Clipping', 'on');
end
