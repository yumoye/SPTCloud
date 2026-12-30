function sptcloud_simulate(paramsFile, folder)
% Generate the training videos and save them in the format that SPTnet_training.py reads.
% Adapted from SPTnet, (C) 2025-2026 Cheng Bi, Purdue University. See NOTICE.
    [psfobj, sim] = sptcloud_parameters(paramsFile);
    seed = sptcloud_seed(sim);
    fprintf('Random seed: %d\n', seed);
    if ~exist(folder, 'dir'), mkdir(folder); end
    run = datestr(now, 'yyyymmdd_HHMMSS'); %#ok<TNOW1,DATST>
    cells = {'traceposition', 'Hlabel', 'Clabel', 'photonlabel', 'moleculeid', 'duration'};

    for f = 1:sim.Num_file
        N = sim.Videos_per_file;
        data = struct();
        data.seed = seed;  % one seed for all files of a run
        data.timelapsedata = zeros(sim.Image_dims, sim.Image_dims, sim.Frames, N, 'single');
        data.bglabel = zeros(1, N, 'single');
        data.Perlinbglabel = zeros(1, N, 'single');
        for c = 1:numel(cells)
            data.(cells{c}) = cell(N, sim.Max_particles);
        end
        for n = 1:N
            [video, labels] = sptcloud_video(psfobj, sim);
            data.timelapsedata(:, :, :, n) = video;
            data.bglabel(n) = labels.bglabel;
            data.Perlinbglabel(n) = labels.Perlinbglabel;
            for c = 1:numel(cells)
                data.(cells{c})(n, :) = labels.(cells{c});
            end
            if mod(n, 100) == 0
                fprintf('File %d of %d: %d of %d videos\n', f, sim.Num_file, n, N);
            end
        end
        % The file gets its final name last, so nobody can open an incomplete file.
        target = fullfile(folder, sprintf('trainingvideos_%s_%d.mat', run, f));
        save([target '.part'], '-struct', 'data', '-v7.3');
        movefile([target '.part'], target);
        fprintf('Saved %s\n', target);
    end
    disp('The simulation has finished.');
end
